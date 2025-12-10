// content_script.js (improved)
function getTrackInfo() {
    // Title element
    const titleEl =
        document.querySelector(".title.ytmusic-player-bar") ||
        document.querySelector("yt-formatted-string.title") ||
        document.querySelector("ytmusic-player-bar .title");

    // Subtitle links contain artist/album info on YT Music player bar
    const subtitleLinks = document.querySelectorAll("ytmusic-player-bar .subtitle a");
    let artist = null;
    let album = null;

    if (subtitleLinks && subtitleLinks.length > 0) {
        artist = subtitleLinks[0]?.textContent?.trim() || null;
        if (subtitleLinks.length > 1) {
            album = subtitleLinks[1]?.textContent?.trim() || null;
        }
    } else {
        // fallback: sometimes the byline is in a different element
        const byline = document.querySelector(".byline.ytmusic-player-bar") || document.querySelector("yt-formatted-string.byline");
        if (byline) artist = byline.textContent.trim();
    }

    // Video ID via canonical watch link inside the DOM
    let videoId = null;
    const link = document.querySelector('a[href*="watch?v="]');
    if (link) {
        const match = link.href.match(/[?&]v=([A-Za-z0-9_\-]+)/);
        if (match) videoId = match[1];
    } else {
        // fallback: data-video-id attributes sometimes exist
        const player = document.querySelector("ytmusic-player-bar");
        if (player && player.hasAttribute && player.getAttribute("video-id")) {
            videoId = player.getAttribute("video-id");
        }
    }

    return {
        title: titleEl ? titleEl.textContent.trim() : null,
        artist: artist,
        album: album,
        videoId: videoId
    };
}

// existing rest of script logic stays the same; make sure you post the same payload keys the server expects:
// video_id => videoId
// title => title
// artist => artist
// album => album
