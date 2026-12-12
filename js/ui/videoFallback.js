/**
 * Video playback fallback handler for iOS web apps
 * Gracefully falls back to static poster image when autoplay fails
 */

const COMPACT_VIEWPORT = '(max-width: 768px)';

function isCompactViewport() {
    if (typeof window.matchMedia !== 'function') {
        return true;
    }

    return window.matchMedia(COMPACT_VIEWPORT).matches;
}

function hydrateSource(video) {
    if (video.getAttribute('src') || video.currentSrc) {
        return;
    }

    const dataSrc = video.dataset.src;
    if (!dataSrc) {
        return;
    }

    video.setAttribute('src', dataSrc);
    video.load();
}

export function initVideoFallback() {
    const videoContainer = document.querySelector('.video-background');
    const video = videoContainer?.querySelector('video');

    if (!video || !videoContainer) {
        return;
    }

    // css/main_index.css hides .video-background above 768px. Leaving the
    // element without a src there means no poster and no video request.
    if (!isCompactViewport()) {
        return;
    }

    hydrateSource(video);

    // Get fallback image from poster attribute
    const fallbackImage = video.poster || './assets/mobile_bg.jpg';

    // Set up fallback function
    const fallbackToStaticImage = () => {
        // Hide video element
        video.style.display = 'none';

        // Apply static background to container
        videoContainer.style.backgroundImage = `url(${fallbackImage})`;
        videoContainer.style.backgroundSize = 'cover';
        videoContainer.style.backgroundPosition = 'center center';
        videoContainer.style.backgroundRepeat = 'no-repeat';
    };

    // Try to play video with timeout fallback
    const playPromise = video.play();

    if (playPromise !== undefined) {
        playPromise.catch((error) => {
            // eslint-disable-next-line no-console
            console.warn('Video autoplay failed:', error);
            // Autoplay failed, use fallback
            fallbackToStaticImage();
        });
    } else {
        // Older browsers without play() promise support
        // Set up event listeners for fallback
        video.addEventListener('loadstart', () => {
            // Give video a chance to start playing
            setTimeout(() => {
                if (video.paused || video.ended) {
                    fallbackToStaticImage();
                }
            }, 1000);
        });
    }

    // Additional fallback: if video fails to load
    video.addEventListener('error', fallbackToStaticImage);

    // Fallback for network issues
    video.addEventListener('stalled', () => {
        setTimeout(() => {
            if (video.paused || video.ended) {
                fallbackToStaticImage();
            }
        }, 2000);
    });
}
