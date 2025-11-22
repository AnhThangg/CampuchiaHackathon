// GET tất cả bài pending
import Post from "../models/post.model.js";


export const getPendingPosts = async (req, res) => {
  try {
    const posts = await Post.find({ status: "pending" }).sort({ createdAt: -1 });
    res.json(posts);
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
};

// POST Approve
export const approvePost = async (req, res) => {
  try {
    const { id } = req.params;
    const post = await Post.findById(id);
    if (!post) return res.status(404).json({ message: "Post not found" });

    post.status = "approved";
    await post.save();

    broadcastPost(post); // đẩy bài lên feed
    res.json(post);
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
};

// POST Reject
export const rejectPost = async (req, res) => {
  try {
    const { id } = req.params;
    await Post.findByIdAndDelete(id);
    res.json({ message: "Post rejected and deleted" });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
};