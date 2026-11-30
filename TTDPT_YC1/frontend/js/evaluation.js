// TV2: đánh giá và so sánh video.

export function init(root, app) {
  const find = (selector) => root.querySelector(selector);
  const select = find("#eval-experiment");
  const runButton = find("#eval-run");
  const status = find("#eval-status");
  const encodingResults = new Map();

  app.on("encoding:done", (result) => {
    if (encodingResults.size === 0) select.replaceChildren();
    encodingResults.set(result.experiment_id, result);
    select.add(new Option(result.experiment_id, result.experiment_id));
    runButton.disabled = false;
  });

  runButton.addEventListener("click", async () => {
    const encodingResult = encodingResults.get(select.value);
    if (!encodingResult) return;
    runButton.disabled = true;
    try {
      app.showStatus(status, "Đang đánh giá…");
      const result = await app.postJson("/api/evaluate", encodingResult);
      find("#eval-reference").src = result.reference_preview_path;
      find("#eval-decoded").src = result.preview_path;
      find("#eval-psnr").textContent = result.psnr_db.toFixed(2);
      find("#eval-ssim").textContent = result.ssim.toFixed(4);
      app.showStatus(status, "Đánh giá xong.");
      app.emit("evaluation:done", result);
    } catch (error) {
      app.showError(status, error);
    } finally {
      runButton.disabled = false;
    }
  });

  // TODO(TV2): đồng bộ phát/tạm dừng/tua giữa hai video; chọn cặp video thủ công.
}
