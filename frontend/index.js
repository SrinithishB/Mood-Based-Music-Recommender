const API_URL = "http://localhost:5000";

let selectedFile = null;
let currentTracks = [];
let currentPlayingIndex = -1;
let player = null;
let cameraStream = null;

// Elements
const uploadBox = document.getElementById("uploadBox");
const fileInput = document.getElementById("fileInput");
const uploadSection = document.getElementById("uploadSection");
const cameraSection = document.getElementById("cameraSection");
const cameraVideo = document.getElementById("cameraVideo");
const cameraBtn = document.getElementById("cameraBtn");
const captureBtn = document.getElementById("captureBtn");
const closeCameraBtn = document.getElementById("closeCameraBtn");
const captureCanvas = document.getElementById("captureCanvas");
const previewSection = document.getElementById("previewSection");
const previewImage = document.getElementById("previewImage");
const analyzeBtn = document.getElementById("analyzeBtn");
const loading = document.getElementById("loading");
const results = document.getElementById("results");
const errorMsg = document.getElementById("errorMsg");
const languageSelect = document.getElementById("languageSelect");
const limitInput = document.getElementById("limitInput");
const audioPlayer = document.getElementById("audioPlayer");
const nowPlaying = document.getElementById("nowPlaying");
const currentTrackName = document.getElementById("currentTrackName");

// YouTube Player API
function onYouTubeIframeAPIReady() {
  console.log("YouTube API Ready");
}

function createYouTubePlayer(videoId) {
  if (player) {
    player.loadVideoById(videoId);
  } else {
    player = new YT.Player("youtubePlayer", {
      height: "80",
      width: "100%",
      videoId: videoId,
      playerVars: {
        autoplay: 1,
        controls: 1,
        modestbranding: 1,
        rel: 0,
      },
      events: {
        onStateChange: onPlayerStateChange,
      },
    });
  }
}

function onPlayerStateChange(event) {
  if (event.data == YT.PlayerState.ENDED) {
    playNext();
  }
}

// Event Listeners
uploadBox.addEventListener("click", () => fileInput.click());
fileInput.addEventListener("change", handleFileSelect);
cameraBtn.addEventListener("click", openCamera);
captureBtn.addEventListener("click", capturePhoto);
closeCameraBtn.addEventListener("click", closeCamera);
analyzeBtn.addEventListener("click", analyzeImage);

uploadBox.addEventListener("dragover", (e) => {
  e.preventDefault();
  uploadBox.classList.add("dragover");
});

uploadBox.addEventListener("dragleave", () => {
  uploadBox.classList.remove("dragover");
});

uploadBox.addEventListener("drop", (e) => {
  e.preventDefault();
  uploadBox.classList.remove("dragover");
  const files = e.dataTransfer.files;
  if (files.length > 0) {
    handleFile(files[0]);
  }
});

audioPlayer.addEventListener("ended", () => {
  playNext();
});

// Camera Functions
async function openCamera() {
  try {
    cameraStream = await navigator.mediaDevices.getUserMedia({
      video: {
        width: { ideal: 1280 },
        height: { ideal: 720 },
        facingMode: "user",
      },
    });

    cameraVideo.srcObject = cameraStream;
    uploadSection.style.display = "none";
    cameraSection.style.display = "block";
    previewSection.style.display = "none";
  } catch (error) {
    showError(
      "Camera access denied. Please allow camera permissions in your browser settings."
    );
    console.error("Camera error:", error);
  }
}

function closeCamera() {
  if (cameraStream) {
    cameraStream.getTracks().forEach((track) => track.stop());
    cameraStream = null;
  }
  cameraSection.style.display = "none";
  uploadSection.style.display = "block";
}

function capturePhoto() {
  const canvas = captureCanvas;
  const video = cameraVideo;

  canvas.width = video.videoWidth;
  canvas.height = video.videoHeight;

  const ctx = canvas.getContext("2d");
  ctx.drawImage(video, 0, 0, canvas.width, canvas.height);

  canvas.toBlob(
    (blob) => {
      const file = new File([blob], "camera-capture.jpg", {
        type: "image/jpeg",
      });
      handleFile(file);
      closeCamera();
    },
    "image/jpeg",
    0.95
  );
}

// File Handling
function handleFileSelect(e) {
  const file = e.target.files[0];
  if (file) {
    handleFile(file);
  }
}

function handleFile(file) {
  if (!file.type.startsWith("image/")) {
    showError("Please upload an image file");
    return;
  }

  if (file.size > 5 * 1024 * 1024) {
    showError("File size must be less than 5MB");
    return;
  }

  selectedFile = file;

  const reader = new FileReader();
  reader.onload = (e) => {
    previewImage.src = e.target.result;
    previewSection.style.display = "block";
    uploadSection.style.display = "none";
    cameraSection.style.display = "none";
    analyzeBtn.disabled = false;
  };
  reader.readAsDataURL(file);

  hideError();
}

// Analysis
async function analyzeImage() {
  if (!selectedFile) return;

  loading.style.display = "block";
  results.style.display = "none";
  analyzeBtn.disabled = true;
  hideError();

  try {
    const formData = new FormData();
    formData.append("image", selectedFile);
    formData.append("limit", limitInput.value);

    const language = languageSelect.value;
    if (language) {
      formData.append("language", language);
    }

    const response = await fetch(`${API_URL}/api/analyze-face`, {
      method: "POST",
      body: formData,
    });

    const data = await response.json();

    if (!data.success) {
      throw new Error(data.error || "Analysis failed");
    }

    displayResults(data);
  } catch (error) {
    showError(error.message);
  } finally {
    loading.style.display = "none";
    analyzeBtn.disabled = false;
  }
}

function displayResults(data) {
  currentTracks = data.tracks;

  const emotionEmojis = {
    HAPPY: "😊",
    SAD: "😢",
    ANGRY: "😠",
    CALM: "😌",
    CONFUSED: "😕",
    DISGUSTED: "🤢",
    SURPRISED: "😲",
    FEAR: "😨",
  };

  const emoji = emotionEmojis[data.emotion_detected] || "😊";
  document.getElementById(
    "emotionText"
  ).textContent = `${emoji} ${data.emotion_detected}`;
  document.getElementById(
    "moodText"
  ).textContent = `Mood: ${data.mood_mapped.toUpperCase()}`;

  const emotionDetails = document.getElementById("emotionDetails");
  emotionDetails.innerHTML = "";

  Object.entries(data.emotion_scores)
    .sort((a, b) => b[1] - a[1])
    .slice(0, 3)
    .forEach(([emotion, score]) => {
      emotionDetails.innerHTML += `
                        <div class="emotion-detail">
                            <strong>${score.toFixed(1)}%</strong>
                            <small>${emotion}</small>
                        </div>
                    `;
    });

  const tracksGrid = document.getElementById("tracksGrid");
  tracksGrid.innerHTML = "";

  data.tracks.forEach((track, index) => {
    const hasPreview = track.preview_url || track.youtube_url;
    tracksGrid.innerHTML += `
                    <div class="track-card" data-index="${index}">
                        <img src="${
                          track.album_image || "https://via.placeholder.com/80"
                        }" 
                             alt="${track.name}" class="track-image">
                        <div class="track-info">
                            <h3>${track.name}</h3>
                            <p><strong>${track.artists.join(", ")}</strong></p>
                            <p>${track.album}</p>
                            <p style="font-size: 0.9rem; color: #888;">
                                ⭐ ${track.popularity}/100
                                ${
                                  track.preview_url
                                    ? " | 🎵 Spotify"
                                    : track.youtube_url
                                    ? " | 📺 YouTube"
                                    : " | ⚠️ No Preview"
                                }
                            </p>
                        </div>
                        <div class="track-actions">
                            <button class="btn-play" onclick="playTrack(${index})" ${
      !hasPreview ? "disabled" : ""
    }>
                                ${hasPreview ? "▶ Play" : "🚫 No Preview"}
                            </button>
                            <a href="${
                              track.spotify_url
                            }" target="_blank" class="btn-link">Spotify</a>
                        </div>
                    </div>
                `;
  });

  results.style.display = "block";
  results.scrollIntoView({ behavior: "smooth" });
}

// Music Playback
function playTrack(index) {
  const track = currentTracks[index];

  currentPlayingIndex = index;
  currentTrackName.textContent = `${track.name} - ${track.artists.join(", ")}`;
  nowPlaying.style.display = "block";

  document.querySelectorAll(".track-card").forEach((card, i) => {
    if (i === index) {
      card.classList.add("playing");
      const btn = card.querySelector(".btn-play");
      if (btn) btn.innerHTML = "⏸ Playing";
    } else {
      card.classList.remove("playing");
      const btn = card.querySelector(".btn-play");
      if (btn && !btn.disabled) btn.innerHTML = "▶ Play";
    }
  });

  if (track.preview_url) {
    audioPlayer.style.display = "block";
    document.getElementById("youtubePlayer").style.height = "0";
    if (player) player.stopVideo();

    audioPlayer.src = track.preview_url;
    audioPlayer.play().catch(() => tryYouTube(track));
  } else if (track.youtube_url) {
    tryYouTube(track);
  } else {
    showError("No preview available");
    playNext();
  }
}

function tryYouTube(track) {
  if (!track.youtube_url) return;

  audioPlayer.style.display = "none";
  audioPlayer.pause();
  document.getElementById("youtubePlayer").style.height = "80px";

  const videoId = track.youtube_url.split("v=")[1]?.split("&")[0];
  if (videoId && typeof YT !== "undefined" && YT.Player) {
    createYouTubePlayer(videoId);
  }
}

function playNext() {
  if (currentPlayingIndex < currentTracks.length - 1) {
    playTrack(currentPlayingIndex + 1);
  }
}

function showError(message) {
  errorMsg.textContent = "❌ " + message;
  errorMsg.style.display = "block";
  setTimeout(() => (errorMsg.style.display = "none"), 5000);
}

function hideError() {
  errorMsg.style.display = "none";
}
