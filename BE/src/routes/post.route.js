import express from "express";
import { getAllPosts, createPost, addComment } from "../controllers/post.controller.js";

const router = express.Router();

router.get("/", getAllPosts);               // GET all posts
router.post("/", createPost);               // POST new post
router.post("/:id/comment", addComment);    // POST comment

export default router;