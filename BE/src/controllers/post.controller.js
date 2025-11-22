import Post from "../models/post.model.js";
import { broadcastPost, broadcastComment } from "../../server.js"; // import từ server

// Lấy tất cả bài post
export const getAllPosts = async (req, res) => {
  try {
    const posts = await Post.find().sort({ createdAt: -1 });
    res.json(posts);
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
};

// Đăng bài
export const createPost = async (req, res) => {
  try {
    const { author, content } = req.body;

    // Giả sử bạn đã có kết quả check lừa đảo trước client
    const isFraud = req.body.isFraud; // boolean từ client

    const newPost = new Post({
      author,
      content,
      status: isFraud ? "pending" : "approved",
    });

    await newPost.save();

    if (!isFraud) {
      broadcastPost(newPost); // chỉ broadcast nếu bài bình thường
    }

    res.status(201).json(newPost);
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
};

// Thêm bình luận
export const addComment = async (req, res) => {
  try {
    const { id } = req.params;
    const { author, content } = req.body;

    const post = await Post.findById(id);
    post.comments.push({ author, content });
    await post.save();

    // Realtime broadcast bình luận
    broadcastComment(post);

    res.json(post);
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
};