import { useEffect, useId, useRef, useState } from "react";

/**
 * Accessible native <dialog> modal for medical officer alert review (FR-AU-05).
 */
export default function ReviewDialog({ alert, onClose, onSubmit }) {
  const dialogRef = useRef(null);
  const titleId = useId();
  const [status, setStatus] = useState("acknowledged");
  const [reviewedBy, setReviewedBy] = useState("Dr. Patel (Medical Officer)");
  const [reviewNote, setReviewNote] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (alert) {
      setStatus(alert.status === "new" ? "acknowledged" : alert.status);
      setReviewedBy(alert.reviewed_by || "Dr. Patel (Medical Officer)");
      setReviewNote(alert.review_note || "");
      setError("");
      if (!dialog.open) {
        dialog.showModal();
      }
    } else if (dialog.open) {
      dialog.close();
    }
  }, [alert]);

  async function handleSave(e) {
    e.preventDefault();
    if (!alert) return;
    setSaving(true);
    setError("");
    try {
      await onSubmit(alert.alert_id, {
        status,
        reviewed_by: reviewedBy.trim(),
        review_note: reviewNote.trim(),
      });
      onClose();
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <dialog
      ref={dialogRef}
      className="review-dialog"
      aria-labelledby={titleId}
      onClose={() => {
        if (dialogRef.current) dialogRef.current.returnValue = "";
        onClose();
      }}
    >
      {alert && (
        <div className="dialog-body">
          <h1 id={titleId} className="dialog-title">
            Review Potential Outbreak Alert
          </h1>
          <p className="dialog-subtitle">
            <strong>{alert.village_id}</strong> &middot; {alert.condition_group} &middot;{" "}
            {alert.window_start} to {alert.window_end}
          </p>
          <p className="dialog-notice">{alert.notice}</p>

          <form onSubmit={handleSave} className="review-form">
            <label>
              Workflow Status
              <select value={status} onChange={(e) => setStatus(e.target.value)} autoFocus>
                <option value="under_review">Under Review</option>
                <option value="acknowledged">Acknowledged (Investigating)</option>
                <option value="closed">Closed</option>
              </select>
            </label>

            <label>
              Reviewed By
              <input
                type="text"
                required
                value={reviewedBy}
                onChange={(e) => setReviewedBy(e.target.value)}
              />
            </label>

            <label>
              Investigation / Field Note
              <textarea
                rows={3}
                placeholder="e.g., Field health worker notified to verify cases and collect RDTs."
                value={reviewNote}
                onChange={(e) => setReviewNote(e.target.value)}
              />
            </label>

            {error && <p className="form-error">{error}</p>}

            <div className="dialog-actions">
              <button
                type="button"
                className="btn-secondary"
                onClick={() => dialogRef.current?.close()}
              >
                Cancel
              </button>
              <button type="submit" className="btn-primary" disabled={saving}>
                {saving ? "Saving..." : "Save Decision"}
              </button>
            </div>
          </form>
        </div>
      )}
    </dialog>
  );
}
