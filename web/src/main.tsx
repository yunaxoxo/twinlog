import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource/gloock";
import "@fontsource-variable/martian-mono/standard.css";
import { App } from "./App";
import "./index.css";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
