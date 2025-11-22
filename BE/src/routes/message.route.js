import express from "express";
import { getMessages, addMessage } from "../controllers/message.controller.js";

const router = express.Router();

// ✅ Lấy lịch sử tin nhắn
router.get("/:user1/:user2", getMessages);

// ✅ Lưu tin nhắn mới
router.post("/", async (req, res) => {
  try {
    const { sender, receiver, content } = req.body;
    if (!sender || !receiver || !content) {
      return res.status(400).json({ error: "Missing sender, receiver or content" });
    }

    const msg = await addMessage(sender, receiver, content);
    res.status(201).json(msg);
  } catch (err) {
    console.error("❌ Error saving message via API:", err);
    res.status(500).json({ error: err.message });
  }
});

export default router;