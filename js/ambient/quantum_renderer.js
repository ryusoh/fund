const factorialCache = new Map([
    [0, 1],
    [1, 1],
]);

function factorial(n) {
    if (factorialCache.has(n)) {
        return factorialCache.get(n);
    }
    let result = 1;
    for (let i = 2; i <= n; i += 1) {
        result *= i;
    }
    factorialCache.set(n, result);
    return result;
}

function normalization(n) {
    return 1 / Math.sqrt(Math.pow(2, n) * factorial(n) * Math.sqrt(Math.PI));
}

function buildShaderMaterial(THREE, uniforms) {
    const sharedGLSL = `
        const int MAX_H_ORDER = 12;

        float hermite(float n, float x) {
            int ni = int(n + 0.5);
            if (ni <= 0) {
                return 1.0;
            }
            if (ni == 1) {
                return 2.0 * x;
            }
            float hm2 = 1.0;
            float hm1 = 2.0 * x;
            float h = hm1;
            for (int i = 2; i <= MAX_H_ORDER; i++) {
                if (i > ni) {
                    break;
                }
                h = 2.0 * x * hm1 - 2.0 * float(i - 1) * hm2;
                hm2 = hm1;
                hm1 = h;
            }
            return h;
        }

        float psi(float n, float normalization, float x) {
            float herm = hermite(n, x);
            return normalization * exp(-0.5 * x * x) * herm;
        }
    `;

    const vertexShader = `
        precision highp float;

        uniform float time;
        uniform float nx;
        uniform float ny;
        uniform float normalizationX;
        uniform float normalizationY;
        uniform vec2 pointer;
        uniform float energy;
        uniform float degeneracy;

        varying float vIntensity;
        varying float vRadial;
        varying float vRipple;
        varying vec2 vUv;

        ${sharedGLSL}

        void main() {
            vUv = uv;
            vec3 transformed = position;
            float radial = length(transformed.xy);
            float primary = psi(nx, normalizationX, transformed.x) * psi(ny, normalizationY, transformed.y);
            float motion = sin(time * 0.45 + radial * 3.6 + pointer.x * 6.28318);
            float breath = 1.4 + 0.45 * sin(time * 0.6 + energy * 0.32);
            float degeneracyBoost = 1.0 + 0.09 * degeneracy;
            float amplitude = primary * breath * degeneracyBoost;

            float r = max(radial, 0.001);
            vec2 radialDir = transformed.xy / r;
            transformed.xy += radialDir * primary * 0.12 * sin(time * 0.5 + pointer.y * 7.8);
            transformed.z += amplitude + motion * 0.22 + cos(time * 0.35 + pointer.y * 5.3 + transformed.x * 1.7) * 0.12;

            vIntensity = abs(primary);
            vRadial = radial;
            vRipple = motion;

            gl_Position = projectionMatrix * modelViewMatrix * vec4(transformed, 1.0);
        }
    `;

    const fragmentShader = `
        precision highp float;

        uniform float time;
        uniform vec2 pointer;
        uniform float energy;
        uniform float degeneracy;

        varying float vIntensity;
        varying float vRadial;
        varying float vRipple;
        varying vec2 vUv;

        ${sharedGLSL}

        void main() {
            float grain = sin((vUv.x + vUv.y) * 24.0 + time * 2.0) * 0.08;
            float ripple = sin(vUv.x * 48.0 + time * 1.8) * 0.06;
            float tone = vIntensity * 1.65 + vRipple * 0.22 + grain + ripple;
            float rim = 1.0 - smoothstep(0.0, 0.38, abs(vRadial - 0.55));
            float energyBloom = smoothstep(0.18, 0.72, vIntensity) * (0.35 + 0.45 * sin(time * 0.7 + pointer.y * 5.0));
            float degeneracyGlow = clamp(degeneracy * 0.06, 0.0, 0.6);

            float luminance = clamp(0.18 + tone + energyBloom + degeneracyGlow, 0.0, 1.35);
            luminance = pow(luminance, 0.95);

            vec3 color = vec3(luminance);
            color += rim * 0.14;
            color = clamp(color, 0.0, 1.0);

            float alpha = clamp(0.25 + vIntensity * 1.3 + rim * 0.28, 0.3, 0.95);
            vec2 centered = vUv * 2.0 - 1.0;
            float distance = length(centered);
            float edgeFalloff = 1.0 - smoothstep(0.68, 1.05, distance * 1.04);
            color *= edgeFalloff;
            alpha *= edgeFalloff;

            gl_FragColor = vec4(color, alpha);
        }
    `;

    return new THREE.ShaderMaterial({
        uniforms,
        vertexShader,
        fragmentShader,
        transparent: true,
        depthWrite: false,
    });
}

function makeRenderer(THREE, canvas, pixelRatio) {
    const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
    renderer.setPixelRatio(pixelRatio);
    renderer.setClearColor(0x000000, 0);
    return renderer;
}

function createScene(THREE, uniforms) {
    const scene = new THREE.Scene();

    const camera = new THREE.PerspectiveCamera(42, 1, 0.1, 100);
    camera.position.set(0.4, 0.9, 6.2);

    const geometry = new THREE.PlaneGeometry(4.2, 4.2, 220, 220);
    const material = buildShaderMaterial(THREE, uniforms);
    const wave = new THREE.Mesh(geometry, material);
    wave.rotation.x = -0.22;

    const waveGroup = new THREE.Group();
    waveGroup.add(wave);
    scene.add(waveGroup);

    const ringGeometry = new THREE.RingGeometry(1.45, 1.92, 192);
    const ringMaterial = new THREE.ShaderMaterial({
        uniforms: {
            time: uniforms.time,
            pointer: uniforms.pointer,
        },
        vertexShader: `
            precision highp float;
            uniform float time;
            varying vec2 vUv;
            void main() {
                vUv = uv;
                vec3 transformed = position;
                transformed.z += 0.08 * sin(time * 0.65 + uv.x * 18.0);
                gl_Position = projectionMatrix * modelViewMatrix * vec4(transformed, 1.0);
            }
        `,
        fragmentShader: `
            precision highp float;
            uniform float time;
            uniform vec2 pointer;
            varying vec2 vUv;
            void main() {
                vec2 centered = vUv - 0.5;
                float r = length(centered);
                float rim = abs(r - 0.5);
                float glow = 1.0 - smoothstep(0.03, 0.18, rim);
                float flicker = 0.55 + 0.35 * sin(time * 1.6 + pointer.y * 9.2);
                float stripes = 0.5 + 0.5 * sin(time * 0.8 + vUv.x * 32.0);
                float outerFade = 1.0 - smoothstep(0.72, 1.18, length(centered * 1.25));
                float intensity = glow * flicker * (0.4 + 0.4 * stripes) * outerFade;
                vec3 color = vec3(intensity);
                gl_FragColor = vec4(color, intensity * 0.42);
            }
        `,
        transparent: true,
        depthWrite: false,
        side: THREE.DoubleSide,
    });
    const halo = new THREE.Mesh(ringGeometry, ringMaterial);
    halo.rotation.x = 0.4;
    halo.position.z = -0.5;
    scene.add(halo);

    return { scene, camera, waveGroup, halo };
}

function createBackgroundLayer(THREE, { positions, sizes }) {
    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(40, 1, 0.1, 120);
    camera.position.set(0, 0, 7.5);

    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute('position', new THREE.BufferAttribute(positions, 3));
    geometry.setAttribute('aSize', new THREE.BufferAttribute(sizes, 1));

    const material = new THREE.ShaderMaterial({
        uniforms: {
            time: { value: 0 },
            pointer: { value: new THREE.Vector2(0.5, 0.5) },
        },
        vertexShader: `
            precision highp float;
            uniform float time;
            uniform vec2 pointer;
            attribute float aSize;
            varying float vAlpha;
            void main() {
                vec3 transformed = position;
                transformed.xz += normalize(position.xz + 0.001) * sin(time * 0.12 + length(position.xz) * 0.35) * 0.18;
                transformed.y += sin(time * 0.18 + pointer.y * 5.0 + position.y * 0.12) * 0.24;
                vAlpha = 0.35 + 0.45 * abs(sin(time * 0.6 + dot(position.xy, vec2(0.17, 0.13))));
                vec4 mvPosition = modelViewMatrix * vec4(transformed, 1.0);
                gl_Position = projectionMatrix * mvPosition;
                gl_PointSize = aSize * 420.0 / -mvPosition.z;
            }
        `,
        fragmentShader: `
            precision highp float;
            varying float vAlpha;
            void main() {
                float dist = length(gl_PointCoord - 0.5);
                float alpha = smoothstep(0.5, 0.0, dist) * vAlpha;
                gl_FragColor = vec4(vec3(1.0), alpha);
            }
        `,
        transparent: true,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
    });
    const particles = new THREE.Points(geometry, material);
    scene.add(particles);

    return { scene, camera, particles, material };
}

function isRendererContextLost(renderer) {
    const gl = typeof renderer?.getContext === 'function' ? renderer.getContext() : null;
    return Boolean(gl && typeof gl.isContextLost === 'function' && gl.isContextLost());
}

function bindContextRecovery(canvas, onLost, onRestored) {
    if (!canvas || typeof canvas.addEventListener !== 'function') {
        return;
    }
    canvas.addEventListener('webglcontextlost', (event) => {
        if (event && typeof event.preventDefault === 'function') {
            event.preventDefault();
        }
        onLost();
    });
    canvas.addEventListener('webglcontextrestored', onRestored);
}

export function createQuantumRenderer(THREE, { wave, background, pixelRatio, particles }) {
    const state = { nx: 1, ny: 0 };
    const uniforms = {
        time: { value: 0 },
        nx: { value: state.nx },
        ny: { value: state.ny },
        normalizationX: { value: normalization(state.nx) },
        normalizationY: { value: normalization(state.ny) },
        pointer: { value: new THREE.Vector2(0.5, 0.5) },
        energy: { value: state.nx + state.ny + 1 },
        degeneracy: { value: state.nx + state.ny + 1 },
    };

    const renderer = makeRenderer(THREE, wave, pixelRatio);
    const backgroundRenderer = makeRenderer(THREE, background, pixelRatio);
    const { scene: waveScene, camera: waveCamera, waveGroup, halo } = createScene(THREE, uniforms);
    const {
        scene: backgroundScene,
        camera: backgroundCamera,
        particles: backgroundParticles,
        material: backgroundMaterial,
    } = createBackgroundLayer(THREE, particles);

    let waveContextLost = isRendererContextLost(renderer);
    let backgroundContextLost = isRendererContextLost(backgroundRenderer);

    let size;
    function resize(nextSize) {
        size = nextSize;
        const { width, height, rect } = size;
        if (!backgroundContextLost && !isRendererContextLost(backgroundRenderer)) {
            backgroundRenderer.setSize(width, height, false);
            backgroundCamera.aspect = width / Math.max(1, height);
            backgroundCamera.updateProjectionMatrix();
        }

        if (!waveContextLost && !isRendererContextLost(renderer)) {
            const aspect = rect.width / Math.max(1, rect.height);
            renderer.setSize(Math.max(1, rect.width), Math.max(1, rect.height), false);
            waveCamera.aspect = aspect || 1;
            waveCamera.updateProjectionMatrix();
        }
    }

    bindContextRecovery(
        wave,
        () => {
            waveContextLost = true;
        },
        () => {
            waveContextLost = false;
            if (size) {
                resize(size);
            }
        }
    );
    bindContextRecovery(
        background,
        () => {
            backgroundContextLost = true;
        },
        () => {
            backgroundContextLost = false;
            if (size) {
                resize(size);
            }
        }
    );

    function render({ now, state: input }) {
        if (uniforms.nx.value !== input.nx || uniforms.ny.value !== input.ny) {
            uniforms.nx.value = input.nx;
            uniforms.ny.value = input.ny;
            uniforms.normalizationX.value = normalization(input.nx);
            uniforms.normalizationY.value = normalization(input.ny);
            uniforms.energy.value = input.nx + input.ny + 1;
            uniforms.degeneracy.value = uniforms.energy.value;
        }
        const timeSeconds = now * 0.001;
        uniforms.time.value = timeSeconds;

        const currentPointer = uniforms.pointer.value;
        currentPointer.set(input.pointerX, input.pointerY);

        const pointerOffsetX = (currentPointer.x - 0.5) * 1.1;
        const pointerOffsetY = (currentPointer.y - 0.5) * 1.1;

        waveGroup.rotation.z = Math.sin(timeSeconds * 0.35) * 0.25 + pointerOffsetX * 0.35;
        waveGroup.rotation.x = -0.24 + Math.sin(timeSeconds * 0.27) * 0.08 + pointerOffsetY * 0.18;
        waveGroup.position.x = pointerOffsetX * 0.4;
        waveGroup.position.y = pointerOffsetY * 0.35;

        halo.rotation.z = timeSeconds * 0.35;
        halo.rotation.x = 0.42 + pointerOffsetY * 0.4;
        halo.position.y = Math.sin(timeSeconds * 0.6) * 0.12;

        backgroundMaterial.uniforms.time.value = timeSeconds;
        backgroundMaterial.uniforms.pointer.value.copy(currentPointer);
        backgroundParticles.rotation.y = input.rotationY;
        backgroundParticles.rotation.z = input.rotationZ;

        const orbit = timeSeconds * 0.26;
        waveCamera.position.x = Math.sin(orbit) * 1.1 + pointerOffsetX * 0.6;
        waveCamera.position.y = 0.75 + Math.sin(timeSeconds * 0.18) * 0.4 + pointerOffsetY * 0.5;
        waveCamera.position.z = 6.2 + Math.cos(orbit) * 0.55;
        waveCamera.lookAt(0, 0, 0);

        backgroundCamera.position.x = Math.sin(timeSeconds * 0.1) * 1.6 + pointerOffsetX * 1.4;
        backgroundCamera.position.y = pointerOffsetY * 1.8;
        backgroundCamera.position.z = 7.5 + Math.cos(timeSeconds * 0.08) * 0.6;
        backgroundCamera.lookAt(0, 0, 0);

        if (!backgroundContextLost && !isRendererContextLost(backgroundRenderer)) {
            backgroundRenderer.render(backgroundScene, backgroundCamera);
        }
        if (!waveContextLost && !isRendererContextLost(renderer)) {
            renderer.render(waveScene, waveCamera);
        }
    }
    return { resize, render };
}
