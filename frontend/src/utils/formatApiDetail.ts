export default function formatApiDetail(detail: any): string | null {
  if (!detail) return null;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((d) => d?.msg || d?.message || (typeof d === "string" ? d : JSON.stringify(d)))
      .join("; ");
  }
  if (typeof detail === "object") {
    if (detail.detail) return detail.detail;
    if (detail.msg) return detail.msg;
    if (detail.message) return detail.message;
    try {
      return JSON.stringify(detail);
    } catch (_){
      return String(detail);
    }
  }
  return String(detail);
}
