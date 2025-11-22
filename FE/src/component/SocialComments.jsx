import React, { useState, useEffect } from "react";
import { Box, TextField, Button, Typography, Avatar } from "@mui/material";
import { SERVER_URL } from "../config/server.js";
import { io } from "socket.io-client";
import UserHoverCard from "./UserHoverCard.jsx"; // import component mới


const socket = io(SERVER_URL);

const SocialComments = ({ post, account }) => {
  const [showComments, setShowComments] = useState(false); // ẩn hiện
  const [comment, setComment] = useState("");
  const [comments, setComments] = useState(post.comments || []);

  useEffect(() => {
    socket.on("newComment", (updatedPost) => {
      if (updatedPost._id === post._id) {
        setComments(updatedPost.comments); // cập nhật tất cả comment mới
      }
    });

    return () => socket.off("newComment");
  }, [post._id]);

  const submitComment = async () => {
    if (!comment.trim()) return;

    const body = { author: account, content: comment };

    try {
      await fetch(`${SERVER_URL}/api/posts/${post._id}/comment`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });

      setComment(""); // reset input
      // ❌ Không emit từ client nữa
    } catch (err) {
      console.error("Lỗi khi gửi comment:", err);
    }
  };

  return (
    <Box sx={{ mt: 1 }}>
      {/* Nút mở form bình luận */}
      <Button
        variant="text"
        size="small"
        onClick={() => setShowComments(!showComments)}
        sx={{ textTransform: "none", fontWeight: 600 }}
      >
        Bình luận ({comments.length})
      </Button>

      {/* Form + danh sách bình luận */}
      {showComments && (
        <Box sx={{ mt: 1, display: "flex", flexDirection: "column", gap: 1.5 }}>
          {comments.map((c, i) => (
            <Box
              key={i}
              sx={{
                display: "flex",
                flexDirection: "column",
                gap: 0.5,
              }}
            >
              {/* Thay avatar + tên bằng UserHoverCard */}
              <UserHoverCard username={c.author} />

              <Box sx={{ bgcolor: "#f0f2f5", px: 2, py: 1, borderRadius: 2, ml: 4 }}>
                <Typography sx={{ fontSize: 12 }}>{c.content}</Typography>
              </Box>
            </Box>
          ))}

          {/* Form bình luận */}
          <Box sx={{ display: "flex", alignItems: "center", gap: 1, mt: 1 }}>
            <TextField
              fullWidth
              size="small"
              placeholder="Viết bình luận..."
              value={comment}
              onChange={(e) => setComment(e.target.value)}
            />
            <Button variant="contained" onClick={submitComment}>
              Gửi
            </Button>
          </Box>
        </Box>
      )}
    </Box>
  );
};

export default SocialComments;