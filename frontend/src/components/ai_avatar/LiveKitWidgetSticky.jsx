import React, { useState, useCallback, useEffect, useRef } from "react";
import { LiveKitRoom, RoomAudioRenderer, useRoomContext } from "@livekit/components-react";
import { RoomEvent } from "livekit-client";
import { X, ShieldCheck, MessageSquare } from "lucide-react";
import "@livekit/components-styles";
import AvatarVoiceAgent from "./AvatarVoiceAgent";
import api from "../../api/axios.js";
import { useNavigate, useLocation } from "react-router-dom";

// Inner component to handle room events
const RoomDataListener = ({ navigate, location, onEndCall }) => {
  const room = useRoomContext();

  useEffect(() => {
    if (!room) return;

    const handleDataReceived = (payload, participant, kind, topic) => {
      try {
        const strData = new TextDecoder().decode(payload);
        const msg = JSON.parse(strData);

        if (msg.type === "end_conversation") {
          console.log("Received end_conversation event");
          onEndCall();
        }
        if (msg.type === "navigate" && msg.url) {
          if (location.pathname !== msg.url) {
            console.log(`Navigating to ${msg.url}`);
            navigate(msg.url);
          }
        }
      } catch (e) {
        console.error("Data decode error", e);
      }
    };

    room.on(RoomEvent.DataReceived, handleDataReceived);

    return () => {
      room.off(RoomEvent.DataReceived, handleDataReceived);
    };
  }, [room, navigate, location.pathname, onEndCall]);

  return null;
};

const LiveKitWidgetSticky = () => {
  const [token, setToken] = useState(null);
  const [isMuted, setIsMuted] = useState(false);
  const [isOpen, setIsOpen] = useState(false);
  const [hasManuallyClosed, setHasManuallyClosed] = useState(false);
  const [sessionStatus, setSessionStatus] = useState("idle"); // idle, connecting, active, ended
  const tokenRequestedRef = useRef(false);
  const navigate = useNavigate();
  const location = useLocation();

  const startSession = useCallback(async (isManual = false) => {
    if (tokenRequestedRef.current || token) return;

    if (isManual) setHasManuallyClosed(false);

    tokenRequestedRef.current = true;
    setSessionStatus("connecting");
    try {
      const name = `user_${Date.now()}`;
      const res = await api.get("/getToken", { params: { name } });
      setToken(res.data);
      setSessionStatus("active");
    } catch (err) {
      console.error("❌ Token generation failed:", err);
      tokenRequestedRef.current = false;
      setSessionStatus("idle");
    }
  }, [token]);

  // Main Logic: Auto-Connect only on Home Page AND if not manually closed
  useEffect(() => {
    const isHomePage = location.pathname === "/" || location.pathname === "";

    // Auto-start ONLY on home page AND only if we haven't manually closed it yet
    if (isHomePage && !token && !tokenRequestedRef.current && !hasManuallyClosed) {
      console.log("🤖 Auto-starting AI on Home Page...");
      setIsOpen(true);
      startSession(false);
    }
    // If we've moved away from home and no session is active, hide it (Manual Mode)
    else if (!isHomePage && !token) {
      setIsOpen(false);
    }
  }, [location.pathname, startSession, token, hasManuallyClosed]);

  // Trigger navigation when token is received on Home Page
  useEffect(() => {
    const isHomePage = location.pathname === "/" || location.pathname === "";
    if (token && isHomePage) {
      console.log("🚀 Token received, navigating to /products");
      navigate("/products");
    }
  }, [token, location.pathname, navigate]);

  const handleEndCall = useCallback(() => {
    console.log("🔴 Ending call/session");
    // Show "Session Ended" UI
    setSessionStatus("ended");
    
    // Wait a moment before actually closing the widget
    setTimeout(() => {
      setToken(null);
      tokenRequestedRef.current = false;
      setIsOpen(false);
      setHasManuallyClosed(true); // 🛑 STOP the auto-connect loop!
      setSessionStatus("idle");
    }, 2000);
  }, []);

  // When user manually clicks the bubble button
  const handleManualOpen = () => {
    setIsOpen(true);
    if (!token) {
      startSession(true); // Force clear the hasManuallyClosed flag
    }
  };

  if (!isOpen) {
    return (
      <button
        onClick={handleManualOpen}
        className="fixed bottom-6 right-6 z-[9999] w-14 h-14 rounded-full bg-indigo-600 text-white shadow-2xl flex items-center justify-center hover:scale-110 transition-all border border-white/10"
      >
        <MessageSquare size={24} />
      </button>
    );
  }

  return (
    <div className="fixed bottom-6 right-6 z-[9999] w-[340px] bg-[#0b0b0b] border border-white/10 rounded-[28px] shadow-2xl overflow-hidden flex flex-col font-sans text-white">
      <button
        onClick={handleEndCall}
        className="absolute top-4 right-4 z-50 bg-black/40 hover:bg-black/60 backdrop-blur-md p-1.5 rounded-full transition-all border border-white/10"
      >
        <X size={16} />
      </button>

      <div className="relative aspect-[3/4] bg-zinc-950 flex items-center justify-center overflow-hidden">
        {sessionStatus === "ended" && (
           <div className="absolute inset-0 z-50 bg-black/80 backdrop-blur-sm flex flex-col items-center justify-center text-center p-6 animate-fadeIn">
             <div className="w-16 h-16 bg-zinc-800 rounded-full flex items-center justify-center mb-4">
                <MessageSquare size={24} className="text-zinc-400" />
             </div>
             <h3 className="text-xl font-medium text-white mb-1">Session Ended</h3>
             <p className="text-sm text-zinc-400">Thanks for visiting!</p>
           </div>
        )}

        {sessionStatus === "connecting" ? (
          <div className="flex flex-col items-center gap-4">
            <div className="w-16 h-16 rounded-full border-2 border-indigo-500/20 border-t-indigo-500 animate-spin" />
            <p className="text-[10px] text-zinc-500 uppercase tracking-[0.3em] animate-pulse">
              Connecting AI...
            </p>
          </div>
        ) : !token ? (
           /* Fallback if somehow token is null but not connecting/ended */
           <div /> 
        ) : (
          <LiveKitRoom
            serverUrl="wss://ecommerce-xaanlrl1.livekit.cloud"
            token={token}
            connect={true}
            audio={!isMuted}
            onDisconnected={handleEndCall}
            className="w-full h-full relative"
          >
            <RoomAudioRenderer />
            <RoomDataListener
              navigate={navigate}
              location={location}
              onEndCall={handleEndCall}
            />
            <AvatarVoiceAgent
              isMuted={isMuted}
              setIsMuted={setIsMuted}
              onEndCall={handleEndCall}
            />
          </LiveKitRoom>
        )}
      </div>

      <div className="py-2.5 bg-black/90 flex items-center justify-center gap-2 border-t border-white/5">
        <ShieldCheck size={10} className="text-indigo-400" />
        <span className="text-[9px] text-zinc-600 uppercase tracking-widest font-bold">
          Secure AI Session
        </span>
      </div>
    </div>
  );
};

export default LiveKitWidgetSticky;