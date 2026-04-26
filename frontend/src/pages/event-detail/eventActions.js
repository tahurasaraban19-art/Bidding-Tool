import { Send, CheckCircle2, Play, Square, Trophy } from "lucide-react";

const ACTIONS_BY_STATUS = {
  draft:     [{ key: "submit",  label: "Submit for review", icon: Send,         color: "bg-blue-700 hover:bg-blue-800" }],
  submitted: [{ key: "approve", label: "Approve",           icon: CheckCircle2, color: "bg-blue-700 hover:bg-blue-800" }],
  approved:  [{ key: "launch",  label: "Launch event",      icon: Play,         color: "bg-green-700 hover:bg-green-800" }],
  live:      [{ key: "close",   label: "Close event",       icon: Square,       color: "bg-rose-700 hover:bg-rose-800" }],
  closed:    [{ key: "award",   label: "Award winners",     icon: Trophy,       color: "bg-indigo-700 hover:bg-indigo-800" }],
};

export default function getEventActions(status) {
  return ACTIONS_BY_STATUS[status] || [];
}
