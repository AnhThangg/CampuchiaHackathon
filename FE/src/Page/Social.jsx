import React, { useEffect, useState } from "react";
import { Box, TextField, Button, Card, Typography, Avatar, Alert } from "@mui/material";
import { io } from "socket.io-client";
import { SERVER_URL } from "../config/server.js";
import { useParams } from "react-router-dom";
import SocialComments from "../component/SocialComments.jsx";

// Import react-toastify
import { ToastContainer, toast } from "react-toastify";
import "react-toastify/dist/ReactToastify.css";

const socket = io(SERVER_URL);

const Social = () => {
  const { account } = useParams();
  const [posts, setPosts] = useState([]);
  const [newPost, setNewPost] = useState("");
  const [loading, setLoading] = useState(false); // ✅ trạng thái loading

  // Load feed
  useEffect(() => {
    fetch(`${SERVER_URL}/api/posts`)
      .then((res) => res.json())
      .then((data) => setPosts(data));
  }, []);

  // Realtime bài đăng
  useEffect(() => {
    socket.on("newPost", (post) => {
      setPosts((prev) => [post, ...prev]);
    });

    socket.on("newComment", (updatedPost) => {
      setPosts((prev) =>
        prev.map((p) => (p._id === updatedPost._id ? updatedPost : p))
      );
    });

    return () => {
      socket.off("newPost");
      socket.off("newComment");
    };
  }, []);

  const submitPost = async () => {
  if (!newPost.trim()) return;

  setLoading(true);

  let isFraud = false;

  // 1️⃣ Kiểm tra lừa đảo
  try {
    const checkRes = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        message: newPost,
        history: [],
        max_tokens: 800,
        temperature: 0.3
      }),
    });

    const checkData = await checkRes.json();

    if (checkData.status === "Đoạn chat có dấu hiệu lừa đảo") {
      isFraud = true;

      toast.error(
        <div style={{ display: "flex", flexDirection: "column" }}>
          <b>Bài viết có dấu hiệu lừa đảo! Chờ admin phê duyệt.</b>
          <span>{checkData.reply}</span>
        </div>,
        { position: "top-right", autoClose: 5000 }
      );
    }
  } catch (err) {
    toast.error("Lỗi khi kiểm tra lừa đảo!", { position: "top-right" });
    console.error(err);
    setLoading(false);
    return;
  }

  // 2️⃣ Gửi bài viết lên server
  try {
    const body = { author: account, content: newPost, isFraud };
    const res = await fetch(`${SERVER_URL}/api/posts`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });

    const data = await res.json();

    if (!isFraud) {
      // chỉ broadcast nếu approved
      socket.emit("newPost", data);
      toast.success("Đăng bài thành công!", { position: "top-right", autoClose: 3000 });
    } else {
      toast.info("Bài viết đang chờ admin phê duyệt.", { position: "top-right", autoClose: 5000 });
    }

    setNewPost("");
  } catch (err) {
    toast.error("Lỗi khi đăng bài!", { position: "top-right" });
    console.error(err);
  } finally {
    setLoading(false);
  }
};

  return (
    <Box sx={{ width: '100%', margin: 0, padding: 0, backgroundColor: '#f1f2f5' }}>
      <Box sx={{ maxWidth: 600, mx: "auto", mt: 3, p: 2 }}>
        <ToastContainer /> {/* 👈 Hiển thị toast */}

        {/* --- Alert hiển thị khi đang đăng bài --- */}
        {loading && (
          <Alert severity="info" sx={{ mb: 2, textAlign: "center" }}>
            Đang đăng bài...
          </Alert>
        )}

        <Typography variant="h5" sx={{ fontWeight: 600 }}>
          Social Feed — {account}
        </Typography>

        {/* Form đăng bài */}
        <Box sx={{ display: "flex", gap: 2, mt: 2, p: 2, borderRadius: 2, backgroundColor: '#ffffff' }}>
          <TextField
            fullWidth
            label="Bạn đang nghĩ gì?"
            value={newPost}
            onChange={(e) => setNewPost(e.target.value)}
            disabled={loading} // ✅ disable input khi đang loading
          />
          <Button variant="contained" onClick={submitPost} disabled={loading}>
            Đăng
          </Button>
        </Box>

        {/* Feed */}
        <Box sx={{ mt: 3, display: "flex", flexDirection: "column", gap: 2 }}>
          {posts.map((post) => (
            <Card key={post._id} sx={{ p: 2, borderRadius: 2 }}>
              {/* Avatar + Tên người đăng */}
              <Box sx={{ display: "flex", alignItems: "center", gap: 1.5, mb: 1 }}>
                <Avatar sx={{ bgcolor: "#1976d2", width: 32, height: 32, fontSize: 14 }}>
                  {post.author[0].toUpperCase()}
                </Avatar>
                <Typography sx={{ fontWeight: 700 }}>{post.author}</Typography>
              </Box>

              {/* Nội dung bài viết */}
              <Typography sx={{ mt: 1 }}>{post.content}</Typography>

              {/* Bình luận */}
              <SocialComments post={post} account={account} />
            </Card>
          ))}
        </Box>
      </Box>
    </Box>
  );
};

export default Social;