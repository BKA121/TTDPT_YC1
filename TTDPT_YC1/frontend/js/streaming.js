const API = "/api/stream";
const $ = (id) => document.getElementById(id);

let sources = { raw_videos: [], encoded_videos: [], cameras: [], microphones: [] };

async function call(path, options) {
  const res = await fetch(`${API}${path}`, options);
  const data = await res.json();
  if (!res.ok) {
    const detail = Array.isArray(data.detail) ? data.detail.map((d) => d.msg).join("; ") : data.detail;
    throw new Error(detail || `Lỗi ${res.status}`);
  }
  return data;
}

function showError(id, message) {
  $(id).textContent = message || "";
  $(id).classList.toggle("hidden", !message);
}

function server() {
  return { host: $("server-host").value.trim(), port: Number($("server-port").value) };
}

function fillSelect(select, values, emptyText) {
  select.replaceChildren(
    ...(values.length ? values.map((v) => new Option(v, v)) : [new Option(emptyText, "")])
  );
}

// ---------- Phát ----------

function updateForm() {
  const type = $("source-type").value;
  const live = type === "live";
  $("group-live").classList.toggle("hidden", !live);
  $("group-file").classList.toggle("hidden", live);
  $("group-loop").classList.toggle("hidden", live);
  $("group-params").classList.toggle("hidden", type === "encoded");
  const byBitrate = $("param-mode").value === "bitrate";
  $("group-bitrate").classList.toggle("hidden", !byBitrate);
  $("group-qscale").classList.toggle("hidden", byBitrate);
  const files = type === "encoded" ? sources.encoded_videos : sources.raw_videos;
  fillSelect($("source-file"), files.map((f) => f.filename), "-- Chưa có tệp --");
}

async function loadSources() {
  try {
    sources = await call("/local-sources");
    fillSelect($("camera"), sources.cameras, "-- Không thấy webcam --");
    fillSelect($("microphone"), [...sources.microphones], "-- Không dùng micro --");
    updateForm();
  } catch (err) {
    showError("publish-error", err.message);
  }
}

function params() {
  const mode = $("param-mode").value;
  const value = {
    gop_size: Number($("param-gop").value),
    b_frames: Number($("param-bf").value),
    mbd: Number($("param-mbd").value),
    rate_control: mode,
  };
  if (mode === "qscale") value.qscale = Number($("param-qscale").value);
  else value.bitrate_kbps = Number($("param-bitrate").value);
  return value;
}

function showPublishStatus(status) {
  const on = status.is_publishing;
  $("publish-badge").textContent = on ? "ĐANG PHÁT" : "ĐANG TẮT";
  $("publish-badge").className = on ? "badge badge-live" : "badge badge-idle";
  $("publish-fields").disabled = on;
  $("btn-publish").disabled = on;
  $("btn-unpublish").disabled = !on;
  $("publish-info").textContent = on ? `${status.url} · ${Math.floor(status.elapsed_sec)} giây` : "Chưa phát";
  $("publish-command").textContent = on ? status.command.join(" ") : "";
  $("publish-command").classList.toggle("hidden", !on);
  if (status.last_error) showError("publish-error", status.last_error);
}

$("publish-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  showError("publish-error", "");
  const type = $("source-type").value;
  const { host, port } = server();
  const body = {
    server_host: host,
    server_port: port,
    name: $("stream-name").value.trim(),
    source_type: type,
    loop: $("loop").checked,
    params: params(),
  };
  if (type === "live") {
    body.camera = $("camera").value || null;
    body.microphone = $("microphone").value || null;
  } else {
    body.filename = $("source-file").value || null;
  }
  $("btn-publish").disabled = true;
  try {
    showPublishStatus(await call("/publish", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }));
  } catch (err) {
    $("btn-publish").disabled = false;
    showError("publish-error", err.message);
  }
});

$("btn-unpublish").addEventListener("click", async () => {
  showError("publish-error", "");
  try {
    showPublishStatus(await call("/publish/stop", { method: "POST" }));
  } catch (err) {
    showError("publish-error", err.message);
  }
});

// ---------- Xem ----------

function cell(text) {
  const td = document.createElement("td");
  td.textContent = text;
  return td;
}

function messageRow(text) {
  const tr = document.createElement("tr");
  const td = cell(text);
  td.colSpan = 4;
  td.className = "muted";
  tr.append(td);
  return tr;
}

async function listRemote() {
  showError("watch-error", "");
  const { host, port } = server();
  try {
    const data = await call(`/remote?host=${encodeURIComponent(host)}&port=${port}`);
    const rows = data.sources.map((source) => {
      const tr = document.createElement("tr");
      const button = document.createElement("button");
      button.type = "button";
      button.className = "btn-secondary";
      button.textContent = "Xem";
      button.addEventListener("click", () => watch(source.name));
      const action = document.createElement("td");
      action.append(button);
      tr.title = source.tracks.join(" + ");
      tr.append(cell(source.name), cell(source.publisher_ip), cell(source.viewers), action);
      return tr;
    });
    $("remote-list").replaceChildren(...(rows.length ? rows : [messageRow("Server chưa có nguồn nào.")]));
  } catch (err) {
    $("remote-list").replaceChildren(messageRow("Không lấy được danh sách."));
    showError("watch-error", err.message);
  }
}

function watch(name) {
  showError("watch-error", "");
  const { host, port } = server();
  const player = $("player");
  player.src = `${API}/watch?host=${encodeURIComponent(host)}&port=${port}&name=${encodeURIComponent(name)}&t=${Date.now()}`;
  player.play().catch(() => {});
  $("watch-info").textContent = `Đang xem: ${name} (chờ vài giây)`;
  $("btn-unwatch").disabled = false;
}

function resetPlayer(message) {
  const player = $("player");
  player.removeAttribute("src");
  player.load();
  $("watch-info").textContent = message;
  $("btn-unwatch").disabled = true;
}

$("player").addEventListener("playing", () => {
  $("watch-info").textContent = $("watch-info").textContent.replace(" (chờ vài giây)", "");
});
$("player").addEventListener("ended",() => resetPlayer("Nguồn đã kết thúc"));
$("player").addEventListener("error", async () => {
  if (!$("player").getAttribute("src")) return;
  resetPlayer("Chưa xem nguồn nào");
  const status = await call("/watch/status").catch(() => null);
  showError("watch-error", status?.last_error || "Không phát được nguồn này.");
});

$("btn-unwatch").addEventListener("click", async () => {
  resetPlayer("Chưa xem nguồn nào");
  await call("/watch/stop", { method: "POST" }).catch((err) => showError("watch-error", err.message));
});

// ---------- Khởi tạo ----------

$("source-type").addEventListener("change", () => {
  $("stream-name").value = $("source-type").value === "live" ? "webcam" : "video";
  updateForm();
});
$("param-mode").addEventListener("change", updateForm);
$("btn-reload").addEventListener("click", loadSources);
$("btn-list").addEventListener("click", listRemote);

updateForm();
loadSources();
setInterval(async () => {
  const status = await call("/publish/status").catch(() => null);
  if (status) showPublishStatus(status);
}, 1000);
