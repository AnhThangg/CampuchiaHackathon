import express from "express";
import { getPendingPosts, approvePost, rejectPost } from "../controllers/admin.controller.js";

const router = express.Router();

router.get("/pending", getPendingPosts);        // Lấy các bài chờ duyệt
router.post("/:id/approve", approvePost);       // Approve
router.post("/:id/reject", rejectPost);         // Reject

export default router;