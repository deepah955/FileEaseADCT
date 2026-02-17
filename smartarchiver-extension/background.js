chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (msg && msg.type === "compress7z") {
    chrome.runtime.sendNativeMessage(
      "com.smartarchiver.7z",
      { op: "compress7z", name: msg.name, dataBase64: msg.dataBase64 },
      (resp) => {
        if (chrome.runtime.lastError) {
          sendResponse({ ok: false, error: chrome.runtime.lastError.message });
        } else {
          sendResponse(resp || { ok: false, error: "no response" });
        }
      }
    );
    return true;
  }
});


