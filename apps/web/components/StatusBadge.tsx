import { AlertTriangle, CheckCircle2, XCircle } from "lucide-react";
import type { Status } from "@/lib/types";

export function StatusBadge({ status, label }: { status: Status; label?: string }) {
  const Icon = status === "PASS" ? CheckCircle2 : status === "WARN" ? AlertTriangle : XCircle;
  return (
    <span className={`status status-${status.toLowerCase()}`} aria-label={`Trạng thái ${status}`}>
      <Icon size={13} aria-hidden="true" /> {label ?? status}
    </span>
  );
}

