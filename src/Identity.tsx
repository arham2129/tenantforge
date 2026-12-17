import { useId, useState } from "react";
import { Moon, Sun } from "lucide-react";

export function Brand() {
  return (
    <strong className="brand">
      <svg aria-hidden="true" viewBox="0 0 36 38" fill="currentColor">
        <path d="M1 9L17 1 34 9 26 13 17 9 9 13Z M1 13L9 17V30L1 26Z M13 19L34 9V18L21 24V32L13 36Z" />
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
export function Blueprint() {
  const prefix = useId().replaceAll(":", "");
  const ref = (name: string) => "url(#" + prefix + name + ")";
  const slab =
    "M130 141Q120 135 130 129L304 41Q315 35 327 41L508 129Q519 135 508 141L334 230Q322 236 310 230Z";
  return (
    <svg
      className="blueprint"
      aria-hidden="true"
      viewBox="0 0 640 460"
      fill="none"
    >
      <defs>
        <pattern
          id={prefix + "grid"}
          width="72"
          height="36"
          patternUnits="userSpaceOnUse"
        >
          <path
            d="M0 18L36 0L72 18L36 36Z"
            stroke="currentColor"
            strokeOpacity=".14"
            strokeWidth=".85"
          />
        </pattern>
        <linearGradient id={prefix + "front"}>
          <stop stopColor="#638cff" />
          <stop offset=".49" stopColor="#305bfe" />
          <stop offset=".51" stopColor="#103ecf" />
          <stop offset="1" stopColor="#092494" />
        </linearGradient>
        <linearGradient id={prefix + "top"} x2=".8" y2="1">
          <stop stopColor="#fff" />
          <stop offset="1" stopColor="#d4e5ff" />
        </linearGradient>
        <linearGradient id={prefix + "glass"} x2=".9" y2=".8">
          <stop stopColor="#b6e6ff" />
          <stop offset=".6" stopColor="#719aff" />
          <stop offset="1" stopColor="#b4daff" />
        </linearGradient>
        <radialGradient id={prefix + "shadow"}>
          <stop stopColor="#0931cc" stopOpacity=".55" />
          <stop offset="1" stopColor="#1647e7" stopOpacity="0" />
        </radialGradient>
      </defs>
      <path fill={ref("grid")} d="M0 0H640V460H0Z" />
      <ellipse cx="324" cy="337" rx="285" ry="120" fill={ref("shadow")} />
      <g stroke="currentColor" strokeWidth="1.6">
        <path
          d="M0 270L80 230 190 285M440 115L531 70H625M492 263L598 316V385M219 367L112 421H18"
          strokeDasharray="5 5"
        />
        {[
          [80, 230],
          [531, 70],
          [598, 316],
          [112, 421],
        ].map(([x, y]) => (
          <g key={x}>
            <circle cx={x} cy={y} r="7" fill="#fff" />
            <circle cx={x} cy={y} r="3" fill="#204aff" />
          </g>
        ))}
      </g>
      {[2, 1, 0].map((i) => (
        <g key={i} transform={"translate(0 " + i * 80 + ")"}>
          <path
            d="M125 135V155Q125 159 131 162L310 252Q322 258 334 252L508 162Q514 159 514 155V135Z"
            fill={ref("front")}
          />
          <path
            d={slab}
            fill={i === 0 ? ref("top") : i === 1 ? ref("glass") : "#234ef7"}
            stroke={i ? "#c2e1ff" : "#fff"}
            strokeWidth="2"
          />
          <path
            d="M148 135L316 51 491 135 322 220Z"
            stroke={i ? "white" : "#608aff"}
            strokeOpacity=".75"
            strokeDasharray={i === 0 ? "4 5" : "0"}
          />
          {[0, 1, 2].map((n) => (
            <path
              key={n}
              d={"M" + (155 + n * 12) + " " + (160 + n * 6) + "l6 3"}
              stroke="#d1feff"
              strokeWidth="4"
              strokeLinecap="round"
            />
          ))}
          {i > 0 && (
            <path
              d="M158 131L317 79 484 131 321 205Z"
              fill="#052271"
              opacity=".18"
            />
          )}
        </g>
      ))}
      <g fill="#204aff" stroke="#1438d8">
        <path
          d="M243 132L265 121 302 139 375 101 399 113 302 164Z"
          strokeWidth="4"
          strokeLinejoin="round"
        />
      </g>
      <path
        d="M126 162V214M514 162V214M322 258V310M126 244V294M514 244V294M322 337V390"
        stroke="currentColor"
        strokeDasharray="4 5"
      />
    </svg>
  );
}
