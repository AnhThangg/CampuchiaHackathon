import React, { useState } from "react";
import { Box, Avatar, Typography, IconButton, Popper, Paper } from "@mui/material";
import ChatIcon from "@mui/icons-material/Chat";
import { useNavigate } from "react-router-dom";

const UserHoverCard = ({ username }) => {
  const [anchorEl, setAnchorEl] = useState(null);
  const navigate = useNavigate();

  const handleMouseEnter = (event) => setAnchorEl(event.currentTarget);
  const handleMouseLeave = () => setAnchorEl(null);

  const open = Boolean(anchorEl);

  const handleChatClick = () => {
    const currentUser = window.location.pathname.split("/").pop(); // tên tài khoản hiện tại
    navigate(`/Chat/${currentUser}-${username}`);
  };

  return (
    <Box
      onMouseEnter={handleMouseEnter}
      onMouseLeave={handleMouseLeave}
      sx={{ display: "flex", alignItems: "center", gap: 1, cursor: "pointer" }}
    >
      <Avatar sx={{ bgcolor: "#1976d2", width: 32, height: 32, fontSize: 14 }}>
        {username[0].toUpperCase()}
      </Avatar>
      <Typography sx={{ fontWeight: 600 }}>{username}</Typography>

      {/* Popper hover card */}
      <Popper open={open} anchorEl={anchorEl} placement="bottom-start" sx={{ zIndex: 1000 }}>
        <Paper sx={{ p: 1, display: "flex", alignItems: "center", gap: 1 }}>
          <Avatar sx={{ bgcolor: "#1976d2", width: 40, height: 40 }}>{username[0].toUpperCase()}</Avatar>
          <Typography sx={{ fontWeight: 600 }}>{username}</Typography>
          <IconButton size="small" onClick={handleChatClick}>
            <ChatIcon fontSize="small" />
          </IconButton>
        </Paper>
      </Popper>
    </Box>
  );
};

export default UserHoverCard;