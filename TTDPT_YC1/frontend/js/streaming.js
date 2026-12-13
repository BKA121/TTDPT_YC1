const API_BASE = "/api/stream";

let cachedSources = { raw_videos: [], encoded_videos: [] };
let pollTimer = null;

const el = {
  form: document.getElementById("stream-form"),
  protocol: document.getElementById("stream-protocol"),
  sourceType: document.getElementById("stream-source-type"),
  filename: document.getElementById("stream-filename"),
  liveInput: document.getElementById("stream-live-input"),
  targetIp: document.getElementById("stream-target-ip"),
  targetPort: document.getElementById("stream-target-port"),
  loop: document.getElementById("stream-loop"),
  gop: document.getElementById("param-gop"),
  bf: document.getElementById("param-bf"),
  qscale: document.getElementById("param-qscale"),

  groupFile: document.getElementById("group-file-select"),
  groupLive: document.getElementById("group-live-input"),
  groupParams: document.getElementById("group-encode-params"),
  groupLoop: document.getElementById("group-loop"),

  btnStart: document.getElementById("btn-start"),
  btnStop: document.getElementById("btn-stop"),
  btnRefresh: document.getElementById("btn-refresh-sources"),
  btnCopyVlc: document.getElementById("btn-copy-vlc"),

  badge: document.getElementById("stream-badge"),
  timer: document.getElementById("stream-timer"),
  previewImg: document.getElementById("web-preview-img"),
  previewPlaceholder: document.getElementById("preview-placeholder"),
  vlcUrl: document.getElementById("vlc-url-text"),
  targetUrl: document.getElementById("target-url-text"),
  pidText: document.getElementById("pid-text"),
  cmdText: document.getElementById("ffmpeg-cmd-text"),
  errorText: document.getElementById("stream-error"),
};

function formatSeconds(sec) {
  const total = Math.floor(sec || 0);
  const m = String(Math.floor(total / 60)).padStart(2, "0");
  const s = String(total % 60).padStart(2, "0");
  return `${m}:${s}`;
}

function showError(msg) {
  if (!msg) {
    el.errorText.classList.add("hidden");
    el.errorText.textContent = "";
    return;
  }
  el.errorText.textContent = msg;
  el.errorText.classList.remove("hidden");
}

function renderFileOptions() {
  const mode = el.sourceType.value;
  const list = mode === "raw" ? cachedSources.raw_videos : cachedSources.encoded_videos;
  el.filename.innerHTML = "";

  if (!list || list.length === 0) {
    const opt = document.createElement("option");
    opt.value = "";
    opt.textContent =
      mode === "raw"
        ? "-- Chưa có file trong data/raw --"
        : "-- Chưa có file nén trong data/encoded --";
    el.filename.appendChild(opt);
    return;
  }

  list.forEach((item) => {
    const opt = document.createElement("option");
    opt.value = item.filename;
    const sizeMb = (item.size_bytes / (1024 * 1024)).toFixed(2);
    opt.textContent = `${item.filename} (${sizeMb} MB)`;
    el.filename.appendChild(opt);
  });
}

function updateFormVisibility() {
  const mode = el.sourceType.value;
  if (mode === "live") {
    el.groupFile.classList.add("hidden");
    el.groupLoop.classList.add("hidden");
    el.groupLive.classList.remove("hidden");
    el.groupParams.classList.remove("hidden");
  } else {
    el.groupFile.classList.remove("hidden");
    el.groupLoop.classList.remove("hidden");
    el.groupLive.classList.add("hidden");
    el.groupParams.classList.toggle("hidden", mode === "encoded");
    renderFileOptions();
  }
}

async function fetchSources() {
  try {
    const res = await fetch(`${API_BASE}/sources`);
    if (!res.ok) throw new Error("Không tải được danh sách video");
    cachedSources = await res.json();
    renderFileOptions();
  } catch (err) {
    showError(err.message);
  }
}

function applyStatusUI(status) {
  const running = Boolean(status.is_streaming);

  el.badge.textContent = running ? `LIVE (${(status.protocol || "udp").toUpperCase()})` : "IDLE";
  el.badge.className = running ? "badge badge-live" : "badge badge-idle";
  el.timer.textContent = formatSeconds(status.elapsed_sec);

  el.btnStart.disabled = running;
  el.btnStop.disabled = !running;
  [el.protocol, el.sourceType, el.filename, el.liveInput, el.targetIp, el.targetPort, el.loop].forEach(
    (input) => {
      input.disabled = running;
    }
  );

  const defaultProto = el.protocol.value;
  const defaultPort = el.targetPort.value || "1234";
  el.vlcUrl.textContent = running ? status.vlc_connect_url : `${defaultProto}://@:${defaultPort}`;
  el.targetUrl.textContent = running ? status.target_url : "—";
  el.pidText.textContent = running ? String(status.pid) : "—";
  el.cmdText.textContent =
    running && status.command?.length ? status.command.join(" ") : "Chưa khởi chạy";

  if (running) {
    el.previewPlaceholder.classList.add("hidden");
    el.previewImg.classList.remove("hidden");
    if (!el.previewImg.dataset.streaming) {
      el.previewImg.src = `/api/stream/preview?t=${Date.now()}`;
      el.previewImg.dataset.streaming = "1";
    }
  } else {
    el.previewImg.classList.add("hidden");
    el.previewImg.removeAttribute("src");
    delete el.previewImg.dataset.streaming;
    el.previewPlaceholder.classList.remove("hidden");
  }

  if (status.last_error) {
    showError(status.last_error);
  }
}

async function pollStatus() {
  try {
    const res = await fetch(`${API_BASE}/status`);
    if (res.ok) {
      const data = await res.json();
      applyStatusUI(data);
    }
  } catch {
    // Bỏ qua lỗi mạng tạm thời khi polling
  }
}

el.form.addEventListener("submit", async (e) => {
  e.preventDefault();
  showError("");

  const mode = el.sourceType.value;
  const payload = {
    protocol: el.protocol.value,
    source_type: mode,
    target_ip: el.targetIp.value.trim(),
    target_port: Number(el.targetPort.value),
    loop: el.loop.checked,
  };

  if (mode === "live") {
    payload.live_input = el.liveInput.value.trim();
  } else {
    if (!el.filename.value) {
      showError("Vui lòng chọn một tệp video có sẵn trước khi phát.");
      return;
    }
    payload.filename = el.filename.value;
  }

  if (mode === "raw" || mode === "live") {
    payload.params = {
      gop_size: Number(el.gop.value),
      b_frames: mode === "live" ? 0 : Number(el.bf.value),
      mbd: 0,
      rate_control: "qscale",
      qscale: Number(el.qscale.value),
    };
  }

  try {
    const res = await fetch(`${API_BASE}/start`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) {
      throw new Error(data.detail || "Không thể bắt đầu phát luồng");
    }
    applyStatusUI(data);
  } catch (err) {
    showError(err.message);
  }
});

el.btnStop.addEventListener("click", async () => {
  showError("");
  try {
    const res = await fetch(`${API_BASE}/stop`, { method: "POST" });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Lỗi khi dừng luồng");
    applyStatusUI(data);
  } catch (err) {
    showError(err.message);
  }
});

el.btnCopyVlc.addEventListener("click", () => {
  navigator.clipboard.writeText(el.vlcUrl.textContent);
  el.btnCopyVlc.textContent = "Đã copy!";
  setTimeout(() => {
    el.btnCopyVlc.textContent = "Copy";
  }, 1200);
});

el.sourceType.addEventListener("change", updateFormVisibility);
el.protocol.addEventListener("change", () => {
  el.vlcUrl.textContent = `${el.protocol.value}://@:${el.targetPort.value || 1234}`;
});
el.btnRefresh.addEventListener("click", fetchSources);

// Khởi tạo trang
updateFormVisibility();
fetchSources();
pollStatus();
pollTimer = setInterval(pollStatus, 1000);