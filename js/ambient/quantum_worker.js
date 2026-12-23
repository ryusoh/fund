import * as THREE from '../vendor/three.module.js';
import { createQuantumRenderer } from './quantum_renderer.js';

let renderer;
globalThis.onmessage = ({ data }) => {
    if (data.wave) {
        renderer = createQuantumRenderer(THREE, data);
    } else if (data.size) {
        renderer.resize(data.size);
        return;
    } else {
        renderer.render(data);
    }
    globalThis.postMessage(null);
};
