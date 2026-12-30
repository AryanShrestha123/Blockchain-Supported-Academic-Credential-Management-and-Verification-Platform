import { useEffect, useState } from "react";

// Every outcome has a label, an icon-like symbol and text, so colour is never the only signal.
const OUTCOMES = {
  Valid: { cls: "ok", symbol: "✔", help: "Registered by a recognised university issuer and currently valid." },
  Revoked: { cls: "bad", symbol: "✖", help: "This certificate has been withdrawn by the university." },
  Replaced: { cls: "warn", symbol: "↻", help: "This is an earlier version. A newer certificate replaced it." },
  Mismatched: { cls: "bad", symbol: "✖", help: "The uploaded file is not the file that was registered." },
  Unknown: { cls: "bad", symbol: "?", help: "No certificate from a recognised issuer has this identifier." },
  "Temporarily Unverifiable": { cls: "warn", symbol: "!", help: "The blockchain could not be reached. Try again later." },
};

const UUID = /[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/i;
const idFromUrl = () => (window.location.pathname.match(UUID) || [""])[0];

export default function App() {
  const [certId, setCertId] = useState(idFromUrl());
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function call(url, options) {
    setBusy(true); setError(""); setResult(null);
    try {
      const res = await fetch(url, options);
      const body = await res.json();
      if (!res.ok) throw new Error(body.detail || "Request failed");
      setResult(body);
    } catch (e) { setError(e.message); } finally { setBusy(false); }
  }

  const lookup = (id = certId) => id && call(`/api/verify/${id.trim()}/`);
  const verifyFile = (file) => {
    if (!file || !certId) return setError("Enter the certificate ID first, then choose the PDF.");
    const form = new FormData(); form.append("file", file);
    call(`/api/verify/${certId.trim()}/file/`, { method: "POST", body: form });
  };

  useEffect(() => { if (certId) lookup(certId); }, []);   // scanning a QR code opens /verify/<id>

  const view = result && OUTCOMES[result.outcome];
  return (
    <main>
      <h1>Certificate verifier</h1>
      <p className="sub">Check the current status of a university certificate. No login or wallet needed.</p>

      <label htmlFor="cid">Certificate ID</label>
      <div className="row">
        <input id="cid" value={certId} onChange={(e) => setCertId(e.target.value)} placeholder="Paste the ID from the QR code" />
        <button onClick={() => lookup()} disabled={busy || !certId}>Check status (QR lookup)</button>
      </div>

      <label htmlFor="file">Check the document itself</label>
      <input id="file" type="file" accept="application/pdf" onChange={(e) => verifyFile(e.target.files[0])} />
      <p className="hint">A QR lookup shows status only. Upload the PDF to confirm that it is the registered file.</p>

      {busy && <p role="status">Checking…</p>}
      {error && <p className="error" role="alert">{error}</p>}

      {result && view && (
        <section className={`card ${view.cls}`} aria-live="polite">
          <h2><span aria-hidden="true">{view.symbol}</span> {result.outcome}</h2>
          <p>{view.help}</p>
          <p>{result.message}</p>

          {result.replacement && (
            <p className="notice">
              A newer version exists. <a href={result.replacement.verify_url}>View the current certificate</a>
            </p>
          )}
          {result.replaces_earlier_version && <p className="notice">This certificate replaces an earlier version.</p>}

          <dl>
            <dt>Check type</dt><dd>{result.mode === "file" ? "File verification" : "QR lookup (status only)"}</dd>
            {result.issuer && (<><dt>Issuer address</dt><dd className="mono">{result.issuer}</dd></>)}
            <dt>Contract</dt><dd className="mono">{result.contract}</dd>
            <dt>Checked at</dt><dd>{new Date(result.checked_at).toLocaleString()}</dd>
          </dl>
        </section>
      )}
    </main>
  );
}
