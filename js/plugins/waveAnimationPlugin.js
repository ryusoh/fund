import { easeInOutSine } from '@utils/easing.js';
import { PLUGIN_CONFIGS } from '@js/config.js';

// --- Wave Animation Plugin Helpers ---
function _startWaveAnimation(chart) {
    const animState = chart.waveAnimation;
    if (animState.animationFrameId != null || chart.$glass3d?.paused) {
        return;
    }

    const animate = () => {
        if (!chart.canvas || !document.body.contains(chart.canvas) || chart.$glass3d?.paused) {
            // A later chart draw restarts the waves when glass animation resumes.
            _stopWaveAnimation(chart);
            return;
        }

        const meta = chart.getDatasetMeta(0);
        // let currentInnerRadiusValue = 0; // Not directly used for outward expansion logic here
        let currentOuterRadiusValue = 0;
        if (meta && meta.data && meta.data.length) {
            // currentInnerRadiusValue = meta.data[0].innerRadius;
            currentOuterRadiusValue = meta.data[0].outerRadius;
        }

        // Stop if no outer edge (e.g. chart cleared) and no waves left to animate
        if (currentOuterRadiusValue <= 0 && animState.waves.length === 0) {
            _stopWaveAnimation(chart);
            return;
        }

        if (typeof document !== 'undefined' && document.hidden) {
            animState.animationFrameId = requestAnimationFrame(animate);
            return;
        }

        // Update wave states, pass outerRadius for spawning waves from the outside
        updateWaveState(chart, currentOuterRadiusValue > 0 ? currentOuterRadiusValue : 0);
        // glass3dPlugin already drives a 60fps chart.draw() loop when active;
        // avoid a duplicate second full-canvas redraw in the same frame.
        if (chart.$glass3d?.animationFrame == null) {
            chart.draw();
        }

        // Only continue animation if there are active waves or potential to spawn new ones
        if (
            animState.waves.length > 0 ||
            (currentOuterRadiusValue > 0 && animState.waves.length < animState.config.MAX_WAVES)
        ) {
            animState.animationFrameId = requestAnimationFrame(animate);
        } else {
            _stopWaveAnimation(chart); // No waves and no way to make new ones
        }
    };
    animState.animationFrameId = requestAnimationFrame(animate);
}

function _stopWaveAnimation(chart) {
    const animState = chart.waveAnimation;
    if (animState?.animationFrameId != null) {
        cancelAnimationFrame(animState.animationFrameId);
        animState.animationFrameId = null;
    }
}

function updateWaveState(chart, currentOuterRadiusValue) {
    const animState = chart.waveAnimation;
    if (!animState) {
        return;
    }

    const config = animState.config;
    const now = Date.now();

    // Spawn new waves if conditions are met
    if (
        currentOuterRadiusValue > 0 &&
        now - animState.lastSpawnTime > config.SPAWN_INTERVAL &&
        animState.waves.length < config.MAX_WAVES
    ) {
        animState.waves.push({
            radius: currentOuterRadiusValue,
            opacity: config.spawnOpacity,
            spawnRadius: currentOuterRadiusValue,
            targetRadius: currentOuterRadiusValue + config.EXPANSION_DISTANCE,
        });
        animState.lastSpawnTime = now;
    }

    // Update and filter existing waves
    animState.waves = animState.waves.filter((wave) => {
        wave.radius += config.SPEED; // Expand the wave outwards

        // Adjust opacity: fade out as it expands from spawnRadius to targetRadius
        const { SPAWN_OPACITY, EXPANSION_DISTANCE } = config;
        if (EXPANSION_DISTANCE > 0) {
            let progress = 0;
            if (typeof wave.spawnRadius === 'number') {
                progress = Math.min(
                    1,
                    Math.max(0, (wave.radius - wave.spawnRadius) / EXPANSION_DISTANCE)
                );
            } else {
                progress = 1; // Fallback: if spawnRadius is missing, assume fully progressed
            }
            const easedProgress = easeInOutSine(progress);
            wave.opacity = SPAWN_OPACITY * (1 - easedProgress); // Fade from spawnOpacity to 0
        } else {
            wave.opacity = 0; // If no expansion distance, fade out immediately
        }

        // Keep wave if it's still visible and large enough
        return wave.radius < wave.targetRadius && wave.opacity > config.TARGET_OPACITY_FADE;
    });
}

function _manageAnimationState(chart, animState, outerRadius) {
    if (!animState.animationFrameId && outerRadius > 0) {
        _startWaveAnimation(chart);
    } else if (animState.animationFrameId && outerRadius <= 0 && animState.waves.length === 0) {
        _stopWaveAnimation(chart);
    }
}

function _applyWaveClipping(ctx, width, height, centerX, centerY, outerRadius) {
    if (outerRadius > 0 && centerX && centerY) {
        ctx.beginPath();
        ctx.rect(0, 0, width, height);
        ctx.arc(centerX, centerY, outerRadius, 0, Math.PI * 2, true);
        ctx.clip('evenodd');
    }
}

function _drawSingleWave(ctx, wave, centerX, centerY, rgb, outerRadius) {
    if (wave.radius > outerRadius + 3 && wave.opacity > 0 && centerX && centerY) {
        const r = wave.radius;
        const grad = ctx.createRadialGradient(centerX, centerY, 0, centerX, centerY, r);
        const op = wave.opacity;
        grad.addColorStop(0, `rgba(${rgb}, ${op.toFixed(3)})`);
        grad.addColorStop(0.85, `rgba(${rgb}, ${op.toFixed(3)})`);
        grad.addColorStop(0.95, `rgba(${rgb}, ${Math.min(1, op * 1.4).toFixed(3)})`);
        grad.addColorStop(1, `rgba(${rgb}, 0)`);

        ctx.beginPath();
        ctx.arc(centerX, centerY, r, 0, Math.PI * 2);
        ctx.fillStyle = grad;
        ctx.fill();

        ctx.beginPath();
        ctx.arc(centerX, centerY, r, 0, Math.PI * 2);
        ctx.strokeStyle = `rgba(160, 210, 255, ${(op * 0.35).toFixed(3)})`;
        ctx.lineWidth = 1.5;
        ctx.stroke();
    }
}

export const waveAnimationPlugin = {
    id: 'waveCenterAnimation',
    beforeInit: function (chart) {
        // Use the imported configuration
        chart.waveAnimation = {
            waves: [],
            lastSpawnTime: 0,
            animationFrameId: null,
            config: PLUGIN_CONFIGS.WAVE_ANIMATION,
        };
    },
    afterDestroy: function (chart) {
        _stopWaveAnimation(chart);
    },
    // Public method to force start animation (can trigger line 7 defensive check)
    forceStartAnimation: function (chart) {
        if (chart.waveAnimation) {
            _startWaveAnimation(chart);
        }
    },
    beforeDatasetsDraw: function (chart) {
        if (chart.config.type !== 'doughnut' || !chart.waveAnimation) {
            return;
        }

        const animState = chart.waveAnimation;
        const meta = chart.getDatasetMeta(0);
        let outerRadius = 0,
            centerX = 0,
            centerY = 0;
        if (meta && meta.data && meta.data[0]) {
            outerRadius = meta.data[0].outerRadius || 0;
            centerX = meta.data[0].x || 0;
            centerY = meta.data[0].y || 0;
        }

        _manageAnimationState(chart, animState, outerRadius);

        const { ctx } = chart;
        ctx.save();

        _applyWaveClipping(ctx, chart.width, chart.height, centerX, centerY, outerRadius);

        for (let i = 0; i < animState.waves.length; i++) {
            _drawSingleWave(
                ctx,
                animState.waves[i],
                centerX,
                centerY,
                animState.config.BASE_COLOR_RGB_TRIPLET,
                outerRadius
            );
        }

        ctx.restore();
    },
};
