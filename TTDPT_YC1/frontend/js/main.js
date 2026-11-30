// File dùng chung: nạp các section và cung cấp tiện ích cho từng module.
// Các module không import lẫn nhau, chỉ trao đổi qua app.emit() / app.on().

const SECTIONS = ["encoding", "evaluation", "analysis"];

function describeError(status, data) {
  let detail = data?.detail;
  if (Array.isArray(detail)) {
    detail = detail.map((item) => item.msg).join("; ");
  }
  if (status === 501) {
    return `Chưa sẵn sàng: ${detail}`;
  }
  return `Lỗi ${status}: ${detail ?? "không rõ nguyên nhân"}`;
}

async function send(url, options) {
  const response = await fetch(url, options);
  if (!response.ok) {
    const data = await response.json().catch(() => null);
    const error = new Error(describeError(response.status, data));
    error.status = response.status;
    throw error;
  }
  return response;
}

const app = {
  async request(url, options) {
    return (await send(url, options)).json();
  },

  postJson(url, body) {
    return this.request(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  },

  async download(url, filename) {
    const blob = await (await send(url)).blob();
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = filename;
    link.click();
    URL.revokeObjectURL(link.href);
  },

  showStatus(element, message, type = "info") {
    element.textContent = message;
    element.dataset.type = type;
  },

  showError(element, error) {
    this.showStatus(element, error.message, error.status === 501 ? "warning" : "error");
  },

  emit(name, detail) {
    document.dispatchEvent(new CustomEvent(name, { detail }));
  },

  on(name, handler) {
    document.addEventListener(name, (event) => handler(event.detail));
  },
};

async function loadSection(name) {
  const container = document.getElementById(`section-${name}`);
  try {
    container.innerHTML = await (await send(`sections/${name}.html`)).text();
    const module = await import(`./${name}.js`);
    module.init(container, app);
  } catch (error) {
    container.textContent = `Không nạp được phần "${name}": ${error.message}`;
  }
}

SECTIONS.forEach(loadSection);
