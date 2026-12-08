import { ImageResponse } from "next/og";

export const alt = "DevQuiz: quiz z wiedzy fullstack";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

// The card shown when the link is shared. No Polish diacritics on purpose: the built-in font
// of ImageResponse may not contain them, and a missing glyph looks broken in a feed.
export default function OpengraphImage() {
  return new ImageResponse(
    (
      <div
        style={{
          width: "100%",
          height: "100%",
          display: "flex",
          flexDirection: "column",
          justifyContent: "center",
          padding: 80,
          background: "#0b1020",
          color: "#f5f7ff",
        }}
      >
        <div style={{ fontSize: 120, fontWeight: 700 }}>{"{ DevQuiz }"}</div>
        <div style={{ fontSize: 48, marginTop: 24, color: "#9db4ff" }}>
          Pytanie dnia z wiedzy fullstack
        </div>
        <div style={{ fontSize: 32, marginTop: 16, color: "#c7d0f0" }}>
          Python / SQL / frontend / DevOps
        </div>
      </div>
    ),
    size,
  );
}
