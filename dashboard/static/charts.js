async function fetchJSON(url) {
    return await fetch(url).then(r => r.json());
}

async function loadStats() {
    // Minutes
    const mins = await fetchJSON("/api/minutes");
    document.getElementById("minutes").innerText = mins.minutes + " minutes";

    // Top Songs
    const songs = await fetchJSON("/api/top_songs");
    new Chart(document.getElementById("songsChart"), {
        type: 'bar',
        data: {
            labels: songs.map(r => r[0]),
            datasets: [{ label: "Plays", data: songs.map(r => r[1]) }]
        }
    });

    // Top Artists
    const artists = await fetchJSON("/api/top_artists");
    new Chart(document.getElementById("artistsChart"), {
        type: 'bar',
        data: {
            labels: artists.map(r => r[0]),
            datasets: [{ label: "Plays", data: artists.map(r => r[1]) }]
        }
    });

    // Top Albums
    const albums = await fetchJSON("/api/top_albums");
    new Chart(document.getElementById("albumsChart"), {
        type: 'bar',
        data: {
            labels: albums.map(r => r[0] || "Unknown"),
            datasets: [{ label: "Plays", data: albums.map(r => r[1]) }]
        }
    });

    // Timeline
    const timeline = await fetchJSON("/api/timeline");
    new Chart(document.getElementById("timelineChart"), {
        type: 'line',
        data: {
            labels: timeline.map(r => r[0]),
            datasets: [{ label: "Minutes", data: timeline.map(r => r[1] / 60) }]
        }
    });
}

loadStats();
