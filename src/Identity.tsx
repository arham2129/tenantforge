import { useState } from "react";
import { Moon, Sun } from "lucide-react";

export function Brand() {
  return (
    <strong className="brand">
      <svg aria-hidden="true" viewBox="0 0 60 38" fill="currentColor">
        <path d="M0 2H60L55 9H37L30 35H21L28 9H5ZM6 12H24L22 19H11ZM13 22H21L19 29ZM39 12H54L49 19H37ZM36 22H47L42 29H34Z" />
      </svg>
      TenantForge
    </strong>
  );
}
export function Theme() {
  const [dark, set] = useState(
    document.documentElement.dataset.theme === "dark",
  );
  const label = dark ? "Use light theme" : "Use dark theme";
  return (
    <button
      className="theme icon"
      aria-label={label}
      title={label}
      onClick={() => {
        const mode = dark ? "light" : "dark";
        set(!dark);
        document.documentElement.dataset.theme = mode;
        localStorage.setItem("tf-theme", mode);
      }}
    >
      {dark ? <Sun /> : <Moon />}
    </button>
  );
}
export function Express() {
  return (
    <img
      className="express"
      src="/express.png"
      alt=""
      width="1921"
      height="819"
    />
  );
}
