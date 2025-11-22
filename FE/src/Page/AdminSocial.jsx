import React, { useEffect, useState } from "react";
import { Box, Card, Typography, Button, Avatar } from "@mui/material";
import { SERVER_URL } from "../config/server.js";
import { toast } from "react-toastify";

const AdminSocial = () => {
  const [pendingPosts, setPendingPosts] = useState([]);

  const loadPending = async () => {
    const res = await fetch(`${SERVER_URL}/api/admin/posts/pending`);
    const data = await res.json();
    setPendingPosts(data);
  };

  useEffect(() => {
    loadPending();
  }, []);

  const handleApprove = async (id) => {
    await fetch(`${SERVER_URL}/api/admin/posts/${id}/approve`, { method: "POST" });
    toast.success("Approved!");
    loadPending();
  };

  const handleReject = async (id) => {
    await fetch(`${SERVER_URL}/api/admin/posts/${id}/reject`, { method: "POST" });
    toast.info("Rejected!");
    loadPending();
  };

  return (
    <Box sx={{ maxWidth: 800, mx: "auto", mt: 4, display: "flex", flexDirection: "column", gap: 2 }}>
      {pendingPosts.map((post) => (
        <Card key={post._id} sx={{ p: 2 }}>
          <Box sx={{ display: "flex", alignItems: "center", gap: 1, mb: 1 }}>
            <Avatar sx={{ bgcolor: "#1976d2" }}>{post.author[0].toUpperCase()}</Avatar>
            <Typography sx={{ fontWeight: 700 }}>{post.author}</Typography>
          </Box>
          <Typography sx={{ mb: 1 }}>{post.content}</Typography>
          <Box sx={{ display: "flex", gap: 2 }}>
            <Button variant="contained" color="success" onClick={() => handleApprove(post._id)}>Approve</Button>
            <Button variant="outlined" color="error" onClick={() => handleReject(post._id)}>Reject</Button>
          </Box>
        </Card>
      ))}
    </Box>
  );
};

export default AdminSocial;