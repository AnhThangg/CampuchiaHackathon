import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Routes, Route } from "react-router-dom";
import "./index.css";
import App from "./App.jsx";
import Chat from "./Page/Chat.jsx";
import Social from "./Page/Social.jsx";
import AdminSocial from "./Page/AdminSocial.jsx";
// import ScamDetector from "./Page/ScamDetector.jsx";

createRoot(document.getElementById("root")).render(
  <StrictMode>
    <BrowserRouter>
      <Routes>
        {/* Route mặc định */}
        <Route path="/" element={<App />} />

        {/* Route chat theo URL dạng /Chat/ThangNTA-BinhVV */}
        <Route path="/Chat/:chatId" element={<Chat />} />
        <Route path="/social/:account" element={<Social />} />
        <Route path="/AdminSocial" element={<AdminSocial />} />
        {/* <Route path="/ScamDetector" element={<ScamDetector />} /> */}
      </Routes>
    </BrowserRouter>
  </StrictMode>
);