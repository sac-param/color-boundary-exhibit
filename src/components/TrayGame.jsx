import { useRef, useState } from "react";
import html2canvas from "html2canvas";
import { DICE_COLORS } from "../data/diceColors";

const ZONES = {
  BANK: "bank",
  GREEN: "green",
  BLUE: "blue",
};

export default function TrayGame() {
  const captureRef = useRef(null);

  const [screenshotUrl, setScreenshotUrl] = useState(null);
  const [apiStatus, setApiStatus] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [backendResult, setBackendResult] = useState(null);

  const [diceLocations, setDiceLocations] = useState(() => {
    const initial = {};
    DICE_COLORS.forEach((dice) => {
      initial[dice.id] = ZONES.BANK;
    });
    return initial;
  });

  const [draggedId, setDraggedId] = useState(null);

  const moveDice = (diceId, zone) => {
    if (isLoading) return;

    setDiceLocations((prev) => ({
      ...prev,
      [diceId]: zone,
    }));
  };

  const handleDragStart = (event, diceId) => {
    if (isLoading) return;

    setDraggedId(diceId);
    event.dataTransfer.setData("text/plain", String(diceId));
    event.dataTransfer.effectAllowed = "move";
  };

  const handleDragOver = (event) => {
    event.preventDefault();
    event.dataTransfer.dropEffect = "move";
  };

  const handleDrop = (event, zone) => {
    event.preventDefault();

    if (isLoading) return;

    const idFromTransfer = event.dataTransfer.getData("text/plain");
    const diceId = Number(idFromTransfer || draggedId);

    if (!diceId) return;

    moveDice(diceId, zone);
    setDraggedId(null);
  };

  const renderDice = (zone) => {
    return DICE_COLORS.filter((dice) => diceLocations[dice.id] === zone).map(
      (dice) => (
        <div
          key={dice.id}
          className="dice"
          draggable={!isLoading}
          onDragStart={(event) => handleDragStart(event, dice.id)}
          onDragEnd={() => setDraggedId(null)}
          style={{ backgroundColor: dice.hex }}
          title={`${dice.name} ${dice.code}`}
        >
          {dice.id}
        </div>
      )
    );
  };

  const captureTrayScreenshot = async () => {
    console.log("[Frontend] Starting screenshot capture...");
    setApiStatus("Capturing screenshot...");

    if (!captureRef.current) {
      console.error("[Frontend] captureRef is null");
      return null;
    }

    const canvas = await html2canvas(captureRef.current, {
      backgroundColor: "#f5f7f7",
      scale: 2,
      useCORS: true,
    });

    const imageUrl = canvas.toDataURL("image/png");
    setScreenshotUrl(imageUrl);

    console.log("[Frontend] Screenshot captured");
    console.log("[Frontend] Canvas size:", canvas.width, canvas.height);

    return canvas;
  };

  const sendCanvasToBackend = async (canvas) => {
    console.log("[Frontend] Converting canvas to blob...");
    setApiStatus("Sending image to backend...");

    return new Promise((resolve, reject) => {
      canvas.toBlob(async (blob) => {
        if (!blob) {
          reject(new Error("Failed to create image blob"));
          return;
        }

        console.log("[Frontend] Blob created:", {
          size: blob.size,
          type: blob.type,
        });

        const formData = new FormData();
        formData.append("file", blob, "tray-capture.png");

        try {
          console.log("[Frontend] Calling API: POST http://localhost:8000/analyze");

          const response = await fetch("http://localhost:8000/analyze", {
            method: "POST",
            body: formData,
          });

          console.log("[Frontend] API status:", response.status);

          if (!response.ok) {
            const errorText = await response.text();
            throw new Error(`Backend error ${response.status}: ${errorText}`);
          }

          const data = await response.json();
          console.log("[Frontend] Backend response:", data);

          resolve(data);
        } catch (error) {
          console.error("[Frontend] API call failed:", error);
          reject(error);
        }
      }, "image/png");
    });
  };

  const handleSubmit = async () => {
    console.log("[Frontend] Submit clicked");

    const bankDice = DICE_COLORS.filter(
      (dice) => diceLocations[dice.id] === ZONES.BANK
    );

    if (bankDice.length > 0) {
      alert(`Please place all dice before submitting. Remaining: ${bankDice.length}`);
      return;
    }

    try {
      setIsLoading(true);
      setBackendResult(null);
      setApiStatus("Starting analysis...");

      const canvas = await captureTrayScreenshot();

      if (!canvas) {
        setApiStatus("Screenshot failed.");
        alert("Could not capture screenshot.");
        return;
      }

      const result = await sendCanvasToBackend(canvas);

      console.log("[Frontend] Final backend result:", result);
      setBackendResult(result);
      setApiStatus(result.message || "Image analyzed.");
    } catch (error) {
      console.error("[Frontend] Submit error:", error);
      setApiStatus("Failed to send screenshot to backend.");
      alert("Failed to send screenshot to backend. Check console.");
    } finally {
      setIsLoading(false);
    }
  };

  const handleReset = () => {
    if (isLoading) return;

    const initial = {};
    DICE_COLORS.forEach((dice) => {
      initial[dice.id] = ZONES.BANK;
    });

    setDiceLocations(initial);
    setScreenshotUrl(null);
    setBackendResult(null);
    setApiStatus("");
  };

  const detectedDice = backendResult?.detectedDice || [];

  const userGreenDetected = detectedDice
    .filter((dice) => dice.userChoice === "green")
    .sort((a, b) => a.id - b.id);

  const userBlueDetected = detectedDice
    .filter((dice) => dice.userChoice === "blue")
    .sort((a, b) => a.id - b.id);

  const matchedDice = detectedDice
    .filter((dice) => dice.isMatched)
    .sort((a, b) => a.id - b.id);

  const mismatchedDice = detectedDice
    .filter((dice) => !dice.isMatched)
    .sort((a, b) => a.id - b.id);

  const renderDetectedItem = (dice) => {
    const original = dice.originalBelong === "green" ? "Green" : "Blue";
    const choice = dice.userChoice === "green" ? "Green" : "Blue";

    return (
      <div key={dice.id} className="detected-item">
        <span className="mini-color" style={{ backgroundColor: dice.hex }} />
        <span>
          #{dice.id} {dice.name} ({dice.code}) — Original:{" "}
          <strong>{original}</strong>, User chose: <strong>{choice}</strong>{" "}
          <span className={dice.isMatched ? "match-ok" : "match-bad"}>
            {dice.isMatched ? "✓ Matched" : "✕ Different"}
          </span>
        </span>
      </div>
    );
  };

  return (
    <div className="app-shell">
      <header className="header">
        <h1>Where Does Green Become Blue?</h1>
        <p>Drag each color dice into the tray that feels right to you.</p>
      </header>

      <div ref={captureRef} className="capture-area">
        <main className="game-layout">
          <section
            className="tray green-tray"
            onDragOver={handleDragOver}
            onDrop={(event) => handleDrop(event, ZONES.GREEN)}
          >
            <h2>Your Green</h2>
            <div className="tray-dice-area">{renderDice(ZONES.GREEN)}</div>
          </section>

          <section
            className="tray blue-tray"
            onDragOver={handleDragOver}
            onDrop={(event) => handleDrop(event, ZONES.BLUE)}
          >
            <h2>Your Blue</h2>
            <div className="tray-dice-area">{renderDice(ZONES.BLUE)}</div>
          </section>
        </main>
      </div>

      <section
        className="dice-bank"
        onDragOver={handleDragOver}
        onDrop={(event) => handleDrop(event, ZONES.BANK)}
      >
        {renderDice(ZONES.BANK)}
      </section>

      <div className="action-row">
        <button
          className="submit-button"
          onClick={handleSubmit}
          disabled={isLoading}
        >
          {isLoading ? "Analyzing..." : "Submit"}
        </button>

        <button
          className="reset-button-main"
          onClick={handleReset}
          disabled={isLoading}
        >
          Reset
        </button>
      </div>

      {(apiStatus || isLoading) && (
        <div className="status-card">
          {isLoading && <div className="loader" />}
          <p className="api-status">{apiStatus}</p>
        </div>
      )}

      {backendResult && (
        <section className="backend-result">
          <h2>Backend Detection Result</h2>

          <div className="result-summary">
            <div>
              <strong>Detected</strong>
              <span>{backendResult.detectedCount ?? 0}</span>
            </div>
            <div>
              <strong>User Green</strong>
              <span>{backendResult.greenChoiceCount ?? backendResult.greenCount ?? 0}</span>
            </div>
            <div>
              <strong>User Blue</strong>
              <span>{backendResult.blueChoiceCount ?? backendResult.blueCount ?? 0}</span>
            </div>
            <div>
              <strong>Matched</strong>
              <span>{backendResult.matchedCount ?? matchedDice.length}</span>
            </div>
            <div>
              <strong>Different</strong>
              <span>{backendResult.mismatchedCount ?? mismatchedDice.length}</span>
            </div>
            <div>
              <strong>Processing</strong>
              <span>{backendResult.elapsedMs ?? "-"} ms</span>
            </div>
          </div>

          {backendResult.detectedCount !== 15 && (
            <p className="warning-text">
              Warning: Expected 15 dice, but backend detected{" "}
              {backendResult.detectedCount}. Detection needs tuning.
            </p>
          )}

          <div className="detected-columns">
            <div className="detected-panel">
              <h3>User Placed in Green Tray</h3>
              {userGreenDetected.length === 0 ? (
                <p>No dice detected in green tray.</p>
              ) : (
                <div className="detected-list">
                  {userGreenDetected.map(renderDetectedItem)}
                </div>
              )}
            </div>

            <div className="detected-panel">
              <h3>User Placed in Blue Tray</h3>
              {userBlueDetected.length === 0 ? (
                <p>No dice detected in blue tray.</p>
              ) : (
                <div className="detected-list">
                  {userBlueDetected.map(renderDetectedItem)}
                </div>
              )}
            </div>
          </div>

          <div className="detected-columns second-row">
            <div className="detected-panel matched-panel">
              <h3>Matched Original Category</h3>
              {matchedDice.length === 0 ? (
                <p>No matched dice.</p>
              ) : (
                <div className="detected-list">
                  {matchedDice.map(renderDetectedItem)}
                </div>
              )}
            </div>

            <div className="detected-panel mismatch-panel">
              <h3>Different From Original Category</h3>
              {mismatchedDice.length === 0 ? (
                <p>No different choices.</p>
              ) : (
                <div className="detected-list">
                  {mismatchedDice.map(renderDetectedItem)}
                </div>
              )}
            </div>
          </div>

          <details className="raw-json">
            <summary>Raw backend JSON</summary>
            <pre>{JSON.stringify(backendResult, null, 2)}</pre>
          </details>
        </section>
      )}

      {screenshotUrl && (
        <section className="screenshot-preview">
          <h2>Captured Screenshot</h2>
          <img src={screenshotUrl} alt="Captured tray layout" />
        </section>
      )}
    </div>
  );
}