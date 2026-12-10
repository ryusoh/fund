#!/usr/bin/env node
/**
 * One-shot codemod: mechanically fix repetitive checkJs errors in jest tests.
 *
 * Diagnostic-driven: loads jsconfig.test.json, walks tsc diagnostics, and
 * applies small source rewrites at diagnostic positions. Only files under
 * tests/js are touched; app sources stay on the on-edit annotation policy.
 *
 *   node scripts/agents/codemod_js_test_types.js          # apply fixes
 *   node scripts/agents/codemod_js_test_types.js --dry    # count only
 *   node scripts/agents/codemod_js_test_types.js --debug=<path substring>
 *                                                         # dump diagnostic node chains
 *
 * Tsc diagnostic positions used by the rules (verified empirically):
 * TS2339 reports at the property-NAME identifier, not the receiver — use
 * `node.parent.expression` to reach the receiver. A call parameter is a
 * CHILD of the arrow, never an ancestor of the error node — climb to the
 * arrow, then match `arrow.parameters` by name.
 *
 * Rules (docs/frontend/js-typing-strategy.md, Phase 3):
 *   A. TS2339 `recv.mockX(...)` (prop matches /^mock/):
 *      rewrite to `jest.mocked(recv).mockX(...)`. jest.mocked is the
 *      identity at runtime, so behavior is unchanged.
 *   B. TS2353/TS2739/TS2740 object literal (TS2322 literal/arrow RHS):
 *      wrap with a cast to the contextual type when it stringifies sanely.
 *   C. TS2554 wrong call arity into a `jest.fn` impl: rewrite the impl's
 *      parameter list to a rest parameter and destructure referenced names
 *      at the top of the body.
 *   D. TS2339 on a param of the arrow passed to
 *      `jest.mocked(fetch|window.fetch).mockImplementation*`: annotate the
 *      param with a string @type JSDoc tag — SUTs in this repo always fetch
 *      by URL string, so the contextual `string | Request | URL` from
 *      fetch's signature is needlessly wide.
 *
 * Uses the typescript@5 API via the `typescript5` npm alias: the codemod
 * needs the classic programmatic API, while the repo's `typescript` v7
 * package only ships the CLI and an unstable preview API.
 */
const ts = require('typescript5');
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..', '..');
const CONFIG_PATH = path.join(ROOT, 'jsconfig.test.json');
const DRY = process.argv.includes('--dry');
const TESTS_ONLY = /tests[\\/]js[\\/]/;
const MOCK_PROP = /^mock/;
const MAX_TYPE_TEXT = 160;

function loadProgram() {
    const read = (p) => fs.readFileSync(p, 'utf8');
    const config = ts.readConfigFile(CONFIG_PATH, read).config;
    const parsed = ts.parseJsonConfigFileContent(config, ts.sys, ROOT);
    const program = ts.createProgram(parsed.fileNames, parsed.options);
    return { program, checker: program.getTypeChecker() };
}

function nodeAt(sf, pos) {
    let best = sf;
    const walk = (n) => {
        if (n.getStart(sf) <= pos && pos < n.getEnd()) {
            best = n;
            n.forEachChild(walk);
        }
    };
    walk(sf);
    return best;
}

function climbTo(node, kind, maxSteps = 8) {
    let cur = node;
    for (let i = 0; cur && i < maxSteps; i += 1) {
        if (cur.kind === kind) {
            return cur;
        }
        cur = cur.parent;
    }
    return undefined;
}

class Edits {
    constructor() {
        this.byFile = new Map();
        this.counts = { A: 0, B: 0, C: 0, D: 0, skip: 0 };
    }

    add(rule, file, start, end, text) {
        if (!this.byFile.has(file)) {
            this.byFile.set(file, []);
        }
        this.byFile.get(file).push({ rule, start, end, text });
        this.counts[rule] += 1;
    }

    skipped() {
        this.counts.skip += 1;
    }
}

function ruleMockAccess(diag, sf, edits) {
    const node = nodeAt(sf, diag.start);
    let pa = node.kind === ts.SyntaxKind.PropertyAccessExpression ? node : undefined;
    if (!pa && node.parent && node.parent.kind === ts.SyntaxKind.PropertyAccessExpression) {
        pa = node.parent;
    }
    if (!pa || !MOCK_PROP.test(pa.name.getText(sf))) {
        return edits.skipped('A');
    }
    if (pa.expression.getText(sf) === 'jest') {
        return edits.skipped('A');
    }
    const call = pa.parent;
    if (
        call &&
        call.kind === ts.SyntaxKind.CallExpression &&
        call.expression.getText(sf) === 'jest.mocked'
    ) {
        return edits.skipped('A');
    }
    const recv = pa.expression;
    const before = sf.text.slice(Math.max(0, recv.getStart(sf) - 30), recv.getStart(sf));
    if (before.endsWith('jest.mocked(')) {
        return edits.skipped('A');
    }
    const start = recv.getStart(sf);
    const end = recv.getEnd();
    const key = `${sf.fileName}:${start}`;
    if (edits.seen && edits.seen.has(key)) {
        return;
    }
    edits.seen = edits.seen || new Set();
    edits.seen.add(key);
    edits.add('A', sf.fileName, start, end, `jest.mocked(${sf.text.slice(start, end)})`);
}

function literalForObjectDiag(diag, sf) {
    const node = nodeAt(sf, diag.start);
    if (node.kind === ts.SyntaxKind.ObjectLiteralExpression) {
        return node;
    }
    return climbTo(node, ts.SyntaxKind.ObjectLiteralExpression, 4);
}

function castableContextType(checker, literal) {
    const contextual = checker.getContextualType(literal);
    if (!contextual) {
        return undefined;
    }
    const text = checker.typeToString(contextual, undefined, ts.TypeFormatFlags.NoTruncation);
    if (!text || text.length > MAX_TYPE_TEXT) {
        return undefined;
    }
    return text;
}

function alreadyCasted(sf, start) {
    return sf.text.slice(Math.max(0, start - 200), start).includes('@type {');
}

function ruleObjectLiteral(diag, sf, checker, edits) {
    const code = diag.code;
    let literal;
    if (code === ts.Diagnostics.Argument_of_type_0_is_not_assignable_to_parameter_of_type_1.code) {
        const node = nodeAt(sf, diag.start);
        literal =
            node.kind === ts.SyntaxKind.ObjectLiteralExpression
                ? node
                : climbTo(node, ts.SyntaxKind.ObjectLiteralExpression, 4);
    } else {
        literal = literalForObjectDiag(diag, sf);
    }
    if (!literal) {
        return edits.skipped('B');
    }
    const start = literal.getStart(sf);
    if (alreadyCasted(sf, start)) {
        return edits.skipped('B');
    }
    const typeText = castableContextType(checker, literal);
    if (!typeText) {
        return edits.skipped('B');
    }
    const src = sf.text.slice(start, literal.getEnd());
    const key = `${sf.fileName}:${start}`;
    if (edits.seenB && edits.seenB.has(key)) {
        return;
    }
    edits.seenB = edits.seenB || new Set();
    edits.seenB.add(key);
    edits.add('B', sf.fileName, start, literal.getEnd(), `/** @type {${typeText}} */ (${src})`);
}

function plainParams(arrow) {
    if (!arrow.parameters || arrow.parameters.length === 0) {
        return [];
    }
    return arrow.parameters.every(
        (p) =>
            p.name.kind === ts.SyntaxKind.Identifier &&
            !p.dotDotDotToken &&
            !p.initializer &&
            !p.modifiers?.length
    )
        ? arrow.parameters.map((p) => p.name.getText())
        : undefined;
}

function referencedIn(names, text) {
    return names.filter((n) => new RegExp(`\\b${n}\\b`).test(text));
}

function shadowsParam(names, bodyText) {
    return names.some((n) => new RegExp(`\\b(let|const|var|function)\\s+${n}\\b`).test(bodyText));
}

function ruleArity(diag, sf, checker, edits) {
    const node = nodeAt(sf, diag.start);
    const call = climbTo(node, ts.SyntaxKind.CallExpression, 6);
    if (!call) {
        return edits.skipped('C');
    }
    const symbol = checker.getSymbolAtLocation(call.expression);
    const decls = symbol?.declarations ?? [];
    for (const decl of decls) {
        if (decl.kind !== ts.SyntaxKind.VariableDeclaration || !decl.initializer) {
            continue;
        }
        const init = decl.initializer;
        if (
            init.kind !== ts.SyntaxKind.CallExpression ||
            init.expression.getText(sf) !== 'jest.fn' ||
            init.arguments.length === 0
        ) {
            continue;
        }
        const impl = init.arguments[0];
        if (impl.kind !== ts.SyntaxKind.ArrowFunction) {
            return edits.skipped('C');
        }
        if (tryArityEdit(edits, sf, impl)) {
            return;
        }
    }
    edits.skipped('C');
}

function fetchMockArrow(call, sf) {
    if (call.expression.kind !== ts.SyntaxKind.PropertyAccessExpression) {
        return undefined;
    }
    const method = call.expression;
    if (!/^(mockImplementation|mockImplementationOnce)$/.test(method.name.getText(sf))) {
        return undefined;
    }
    const target = method.expression;
    if (target.kind !== ts.SyntaxKind.CallExpression) {
        return undefined;
    }
    const targetText = target.expression.getText(sf);
    if (targetText !== 'jest.mocked' || target.arguments.length !== 1) {
        return undefined;
    }
    const argText = target.arguments[0].getText(sf);
    if (argText !== 'fetch' && argText !== 'window.fetch') {
        return undefined;
    }
    const impl = call.arguments[0];
    return impl && impl.kind === ts.SyntaxKind.ArrowFunction ? impl : undefined;
}

function ruleFetchParam(diag, sf, edits) {
    const node = nodeAt(sf, diag.start);
    const arrow = climbTo(node, ts.SyntaxKind.ArrowFunction, 8);
    if (!arrow) {
        return false;
    }
    const call = arrow.parent;
    if (!call || call.kind !== ts.SyntaxKind.CallExpression) {
        return false;
    }
    if (!fetchMockArrow(call, sf)) {
        return false;
    }
    let recv = node;
    if (
        recv.kind === ts.SyntaxKind.Identifier &&
        recv.parent &&
        recv.parent.kind === ts.SyntaxKind.PropertyAccessExpression
    ) {
        recv = recv.parent.expression;
    }
    if (recv.kind === ts.SyntaxKind.PropertyAccessExpression) {
        recv = recv.expression;
    }
    if (recv.kind !== ts.SyntaxKind.Identifier) {
        return false;
    }
    const name = recv.getText(sf);
    const param = arrow.parameters.find((p) => p.name.getText(sf) === name);
    if (!param || param.type || param.initializer) {
        return false;
    }
    const start = param.getStart(sf);
    const key = `${sf.fileName}:${start}`;
    if (edits.seenD && edits.seenD.has(key)) {
        return true;
    }
    edits.seenD = edits.seenD || new Set();
    edits.seenD.add(key);
    edits.add('D', sf.fileName, start, start, '/** @type {string} */ ');
    return true;
}

function tryArityEdit(edits, sf, arrow) {
    const names = plainParams(arrow);
    if (names === undefined || arrow.parameters.some((p) => p.dotDotDotToken)) {
        return false;
    }
    const key = `${sf.fileName}:${arrow.getStart(sf)}`;
    if (edits.seenC && edits.seenC.has(key)) {
        return true;
    }
    const body = arrow.body;
    const bodyText = body.getText(sf);
    if (/\bargs\b/.test(bodyText)) {
        return false;
    }
    const used = referencedIn(names, bodyText);
    if (shadowsParam(used, bodyText)) {
        return false;
    }
    edits.seenC = edits.seenC || new Set();
    edits.seenC.add(key);
    const paramsStart = arrow.parameters.pos;
    const paramsEnd = arrow.parameters.end;
    if (body.kind === ts.SyntaxKind.Block) {
        const destructure = used.length ? `const [${used.join(', ')}] = args;` : '';
        edits.add('C', sf.fileName, body.getStart(sf) + 1, body.getStart(sf) + 1, destructure);
        edits.add('C', sf.fileName, paramsStart, paramsEnd, '...args');
    } else {
        const destructure = used.length ? `const [${used.join(', ')}] = args; ` : '';
        const expr = body.getText(sf);
        const replacement = `{ ${destructure}return ${expr}; }`;
        edits.add('C', sf.fileName, body.getStart(sf), body.getEnd(), replacement);
        edits.add('C', sf.fileName, paramsStart, paramsEnd, '...args');
    }
    return true;
}

function applyEdits(edits) {
    for (const [file, list] of edits.byFile) {
        const sorted = [...list].sort((a, b) => b.start - a.start);
        let text = fs.readFileSync(file, 'utf8');
        for (const e of sorted) {
            text = text.slice(0, e.start) + e.text + text.slice(e.end);
        }
        if (!DRY) {
            fs.writeFileSync(file, text);
        }
    }
}

function debugChain(diag) {
    const sf = diag.file;
    const node = nodeAt(sf, diag.start);
    console.log(
        `${sf.fileName} (${sf.getLineAndCharacterOfPosition(diag.start).line + 1}): ` +
            ts.flattenDiagnosticMessageText(diag.messageText, ' ')
    );
    let cur = node;
    for (let i = 0; cur && i < 12; i += 1) {
        console.log(
            `  ${i} ${ts.SyntaxKind[cur.kind]} ${JSON.stringify(cur.getText(sf).slice(0, 50))}`
        );
        cur = cur.parent;
    }
}

function main() {
    const { program, checker } = loadProgram();
    const diagnostics = ts.getPreEmitDiagnostics(program);
    const debugTarget = process.argv.find((a) => a.startsWith('--debug='));
    if (debugTarget) {
        const needle = debugTarget.slice('--debug='.length);
        for (const diag of diagnostics) {
            if (diag.file && diag.file.fileName.includes(needle) && diag.start !== undefined) {
                debugChain(diag);
            }
        }
        return;
    }
    const edits = new Edits();
    const handlers = {
        2339: (d, sf) => {
            if (!ruleFetchParam(d, sf, edits)) {
                ruleMockAccess(d, sf, edits);
            }
        },
        2353: (d, sf) => ruleObjectLiteral(d, sf, checker, edits),
        2739: (d, sf) => ruleObjectLiteral(d, sf, checker, edits),
        2740: (d, sf) => ruleObjectLiteral(d, sf, checker, edits),
        2322: (d, sf) => ruleObjectLiteral(d, sf, checker, edits),
        2554: (d, sf) => ruleArity(d, sf, checker, edits),
    };
    for (const diag of diagnostics) {
        if (!diag.file || !TESTS_ONLY.test(diag.file.fileName)) {
            continue;
        }
        const handler = handlers[diag.code];
        if (handler) {
            handler(diag, diag.file);
        }
    }
    applyEdits(edits);
    const files = edits.byFile.size;
    const total = edits.counts.A + edits.counts.B + edits.counts.C + edits.counts.D;
    console.log(
        `${DRY ? 'would apply' : 'applied'} ${total} edits across ${files} files ` +
            `(A: ${edits.counts.A}, B: ${edits.counts.B}, C: ${edits.counts.C}, ` +
            `D: ${edits.counts.D}, skipped: ${edits.counts.skip})`
    );
}

if (require.main === module) {
    main();
}
