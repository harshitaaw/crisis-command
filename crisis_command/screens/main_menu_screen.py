from __future__ import annotations

import json
from typing import Callable, Optional

from PyQt6.QtCore import QObject, QUrl, pyqtSignal, pyqtSlot
from PyQt6.QtWebChannel import QWebChannel
from PyQt6.QtWebEngineCore import QWebEngineSettings
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import QVBoxLayout, QWidget


# Embedded main menu: offline, no CDN, no external images.
_MAIN_MENU_HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>Crisis Command</title>
<script src="qrc:///qtwebchannel/qwebchannel.js"></script>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  html { height: 100%; }
  body {
    height: 100vh;
    overflow: hidden;
    display: flex;
    flex-direction: column;
    background: #000000;
    font-family: system-ui, "Segoe UI", Roboto, Arial, sans-serif;
  }
  #particles {
    position: fixed; inset: 0; z-index: 0;
    width: 100%;
    height: 100%;
    display: block;
    pointer-events: none;
  }
  #worldmap {
    position: fixed; inset: 0; z-index: 1;
    pointer-events: none;
    opacity: 0.35;
    background:
      url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 1200 600'%3E%3Cpath fill='none' stroke='%231a0000' stroke-width='0.8' d='M80 420c40-80 120-120 200-100s160 40 240 20 180-60 260-40 200 80 280 120M100 200c60-40 140-20 200 20s120 80 200 100 180 0 260-40 200-100 280-80M300 480c80 20 160-40 240-20s160 60 240 40'/%3E%3C/svg%3E")
      center / cover no-repeat;
  }
  #scanlines {
    position: fixed; inset: 0; z-index: 2;
    pointer-events: none;
    background: repeating-linear-gradient(
      to bottom,
      rgba(255, 34, 0, 0.03) 0px,
      rgba(255, 34, 0, 0.03) 1px,
      transparent 1px,
      transparent 3px
    );
  }
  #shell {
    position: relative; z-index: 3;
    flex: 1 1 auto;
    min-height: 0;
    display: flex;
    flex-direction: column;
    align-items: center;
    padding: 6px 10px 0;
    width: 100%;
  }
  .title-block {
    flex: 0 0 18%;
    min-height: 0;
    width: 100%;
    display: flex;
    flex-direction: column;
    justify-content: center;
    align-items: center;
    text-align: center;
  }
  h1 {
    font-size: 52px;
    line-height: 1.05;
    font-weight: 900;
    letter-spacing: 0.12em;
    color: #FF2200;
    text-transform: uppercase;
    text-shadow: 0 0 20px #FF2200, 0 0 40px #FF4400;
    animation: titleFlicker 3s ease-in-out infinite;
  }
  @keyframes titleFlicker {
    0%, 100% { opacity: 1; }
    50% { opacity: 0.85; }
  }
  .title-line {
    height: 2px; width: 100%; max-width: 92vw; margin: 6px 0 6px;
    background: linear-gradient(90deg, transparent, #FF2200, #FF4400, #FF2200, transparent);
    box-shadow: 0 0 12px #FF2200;
  }
  .tagline {
    color: #888888;
    font-size: 12px;
    letter-spacing: 6px;
    text-transform: uppercase;
    font-weight: 700;
  }
  .avatar-section {
    flex: 0 0 30%;
    min-height: 0;
    width: 100%;
    display: flex;
    align-items: center;
    justify-content: center;
  }
  #charStage {
    display: flex; align-items: center; justify-content: center;
    max-width: 100%; max-height: 100%;
    animation: breathe 3s ease-in-out infinite;
    transform-origin: 50% 85%;
  }
  @keyframes breathe {
    0%, 100% { transform: scaleY(1) scaleX(1); }
    50% { transform: scaleY(1.02) scaleX(1); }
  }
  #charStage.typing {
    animation: breathe 3s ease-in-out infinite, leanTyping 2.5s ease-in-out infinite;
  }
  @keyframes leanTyping {
    0%, 100% { transform: scaleY(1.02) skewX(0deg); }
    50% { transform: scaleY(1.02) skewX(-3deg); }
  }
  /* Hi-DPI drawing surface; CSS size keeps layout unchanged */
  #charCanvas { display: block; width: 140px; height: 200px; }
  .input-section {
    flex: 0 0 20%;
    min-height: 0;
    width: 100%;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 6px;
    max-width: 440px;
    padding: 0 8px;
  }
  .input-label {
    color: #FF2200;
    font-size: 10px;
    font-weight: 800;
    letter-spacing: 0.16em;
    text-transform: uppercase;
  }
  #cmdrName {
    width: 400px; max-width: 92vw;
    height: 44px;
    padding: 0 16px;
    font-size: 15px;
    color: #fff;
    background: #0d0d0d;
    border: 1px solid #FF2200;
    outline: none;
    border-radius: 4px;
  }
  #cmdrName:focus {
    box-shadow: 0 0 15px #FF2200;
  }
  #cmdrName::placeholder { color: #555; }
  .start-btn-wrap { position: relative; width: 400px; max-width: 92vw; }
  #startBtn {
    position: relative; z-index: 2;
    width: 100%; height: 48px;
    background: #FF2200;
    color: #fff;
    border: none;
    font-size: 16px;
    font-weight: 800;
    letter-spacing: 3px;
    cursor: pointer;
    border-radius: 4px;
    transition: transform 0.12s ease, background 0.15s ease;
  }
  #startBtn:hover {
    background: #FF4400;
    transform: scale(1.02);
  }
  #startBtn:active { transform: scale(0.98); }
  .start-btn-wrap::before {
    content: "";
    position: absolute; z-index: 1;
    left: 50%; top: 50%;
    width: 100%; height: 100%;
    transform: translate(-50%, -50%);
    border-radius: 8px;
    border: 2px solid rgba(255, 34, 0, 0.45);
    animation: pulseRing 2.2s ease-out infinite;
    pointer-events: none;
  }
  @keyframes pulseRing {
    0% { transform: translate(-50%, -50%) scale(0.92); opacity: 0.9; }
    100% { transform: translate(-50%, -50%) scale(1.25); opacity: 0; }
  }
  .main-spacer {
    flex: 1 1 auto;
    min-height: 0;
    width: 100%;
    background: transparent;
  }
  .ticker-wrap {
    flex: 0 0 48px;
    height: 48px;
    width: 100%;
    background: #0d0000;
    border-top: 2px solid #FF2200;
    box-shadow: 0 -2px 14px rgba(255, 34, 0, 0.45);
    display: flex;
    align-items: center;
    overflow: hidden;
    z-index: 4;
  }
  .breaking-badge-wrap {
    flex: 0 0 auto;
    height: 100%;
    display: flex;
    align-items: center;
    padding: 0 6px 0 8px;
  }
  #breakingBadge {
    background: #CC0000;
    color: #fff;
    font-weight: 800;
    font-size: 11px;
    padding: 4px 10px;
    border-radius: 2px;
    white-space: nowrap;
    animation: badgePulse 1.2s ease-in-out infinite;
  }
  @keyframes badgePulse {
    0%, 100% { transform: scale(1); box-shadow: 0 0 0 0 rgba(255, 0, 0, 0.5); }
    50% { transform: scale(1.04); box-shadow: 0 0 10px 2px rgba(255, 40, 40, 0.45); }
  }
  .ticker-track {
    flex: 1;
    overflow: hidden;
    white-space: nowrap;
    position: relative;
    height: 100%;
    display: flex;
    align-items: center;
  }
  .ticker-inner {
    display: inline-block;
    padding-left: 100%;
    animation: tickerScroll 55s linear infinite;
    font-size: 14px;
    font-weight: 500;
    color: #FFFFFF;
  }
  @keyframes tickerScroll {
    0% { transform: translateX(0); }
    100% { transform: translateX(-100%); }
  }
</style>
</head>
<body>
<canvas id="particles"></canvas>
<div id="worldmap"></div>
<div id="scanlines"></div>
<div id="shell">
  <div class="title-block">
    <h1>Crisis Command</h1>
    <div class="title-line"></div>
    <div class="tagline">Know it.&nbsp;&nbsp;Feel it.&nbsp;&nbsp;Fix it.</div>
  </div>
  <div class="avatar-section">
    <div id="charStage">
      <canvas id="charCanvas" width="280" height="400"></canvas>
    </div>
  </div>
  <div class="input-section">
    <div class="input-label">Identify yourself, Commander</div>
    <input type="text" id="cmdrName" maxlength="48" placeholder="Enter your name..." autocomplete="off"/>
    <div class="start-btn-wrap">
      <button type="button" id="startBtn">&#9654;  START MISSION</button>
    </div>
  </div>
  <div class="main-spacer" aria-hidden="true"></div>
</div>
<div class="ticker-wrap">
  <div class="breaking-badge-wrap">
    <span id="breakingBadge">&#9888; BREAKING</span>
  </div>
  <div class="ticker-track">
    <div class="ticker-inner" id="tickerText"></div>
  </div>
</div>
<script>
(function() {
  var headlines = __HEADLINES_JSON__;
  var tickerEl = document.getElementById("tickerText");
  var sep = "   &bull;   ";
  var longText = headlines.join(sep) + sep + headlines.join(sep);
  tickerEl.textContent = longText;

  var badge = document.getElementById("breakingBadge");
  var badgeStates = ["\u26A0 BREAKING", "\uD83D\uDD34 ALERT"];
  var badgeIdx = 0;
  setInterval(function() {
    badgeIdx = 1 - badgeIdx;
    badge.textContent = badgeStates[badgeIdx];
  }, 1500);

  var pctx = document.getElementById("particles").getContext("2d");
  var parts = [];

  function viewportWH() {
    var w = window.innerWidth || document.documentElement.clientWidth || 0;
    var h = window.innerHeight || document.documentElement.clientHeight || 0;
    if (w < 2) w = (typeof screen !== "undefined" && screen.width) ? screen.width : 1280;
    if (h < 2) h = (typeof screen !== "undefined" && screen.height) ? screen.height : 720;
    return { w: Math.max(320, w), h: Math.max(240, h) };
  }

  function seedParticles() {
    var wh = viewportWH();
    var w = wh.w, h = wh.h;
    parts.length = 0;
    for (var i = 0; i < 110; i++) {
      parts.push({
        x: Math.random() * w,
        y: Math.random() * h,
        r: 0.7 + Math.random() * 3,
        vy: 0.1 + Math.random() * 0.48,
        vx: (Math.random() - 0.5) * 0.4,
        a: 0.22 + Math.random() * 0.58
      });
    }
  }

  function resizeParticles() {
    var c = document.getElementById("particles");
    var wh = viewportWH();
    c.width = wh.w;
    c.height = wh.h;
    seedParticles();
  }

  resizeParticles();
  window.addEventListener("resize", resizeParticles);
  window.addEventListener("load", resizeParticles);
  document.addEventListener("visibilitychange", function() {
    if (!document.hidden) resizeParticles();
  });
  requestAnimationFrame(function() {
    resizeParticles();
    requestAnimationFrame(resizeParticles);
  });
  setTimeout(resizeParticles, 30);
  setTimeout(resizeParticles, 200);

  function tickParticles() {
    var w = pctx.canvas.width, h = pctx.canvas.height;
    if (w < 16 || h < 16) {
      requestAnimationFrame(tickParticles);
      return;
    }
    pctx.clearRect(0, 0, w, h);
    for (var i = 0; i < parts.length; i++) {
      var p = parts[i];
      p.y -= p.vy;
      p.x += p.vx;
      if (p.y < -6) { p.y = h + 6; p.x = Math.random() * w; }
      if (p.x < -6) p.x = w + 6;
      if (p.x > w + 6) p.x = -6;
      var grd = pctx.createRadialGradient(p.x, p.y, 0, p.x, p.y, p.r * 4);
      grd.addColorStop(0, "rgba(255,120,60," + p.a + ")");
      grd.addColorStop(0.45, "rgba(255,60,30," + (p.a * 0.7) + ")");
      grd.addColorStop(1, "rgba(255,34,0,0)");
      pctx.fillStyle = grd;
      pctx.beginPath();
      pctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
      pctx.fill();
    }
    requestAnimationFrame(tickParticles);
  }
  requestAnimationFrame(tickParticles);

  var canvas = document.getElementById("charCanvas");
  var ctx = canvas.getContext("2d");
  var blinkOpen = 1;
  var nextBlink = performance.now() + 3000 + Math.random() * 3000;
  var headTilt = 0;
  var LW = 180, LH = 280;

  function drawCharacter(now) {
    var cw = canvas.width, ch = canvas.height;
    ctx.clearRect(0, 0, cw, ch);
    ctx.save();
    ctx.scale(cw / LW, ch / LH);
    ctx.translate(LW / 2, LH / 2 + 8);
    ctx.rotate(headTilt);
    if (typing) ctx.transform(0.94, 0, 0, 1, 4, 0);
    ctx.translate(-LW / 2, -(LH / 2 + 8));

    var skinHi = "#D4A574", skin = "#C68642", skinLo = "#8B5A2E";
    var hair = "#2a1a0f", hairHi = "#4a3220";
    var vest = "#12182a", vestMid = "#1e2840", vestHi = "#2a3858", vestEdge = "#0a0e18";
    var pants = "#0a0c16", pantsHi = "#151a2e";
    var boot = "#0d0806", bootHi = "#2a2018";
    var glove = "#0e1018";

    function rndRect(x, y, rw, rh, r) {
      ctx.beginPath();
      if (ctx.roundRect) ctx.roundRect(x, y, rw, rh, r);
      else {
        ctx.moveTo(x + r, y);
        ctx.lineTo(x + rw - r, y);
        ctx.quadraticCurveTo(x + rw, y, x + rw, y + r);
        ctx.lineTo(x + rw, y + rh - r);
        ctx.quadraticCurveTo(x + rw, y + rh, x + rw - r, y + rh);
        ctx.lineTo(x + r, y + rh);
        ctx.quadraticCurveTo(x, y + rh, x, y + rh - r);
        ctx.lineTo(x, y + r);
        ctx.quadraticCurveTo(x, y, x + r, y);
      }
    }

    ctx.fillStyle = "rgba(0,0,0,0.35)";
    ctx.beginPath();
    ctx.ellipse(90, 268, 38, 7, 0, 0, Math.PI * 2);
    ctx.fill();

    var hg = ctx.createRadialGradient(78, 52, 4, 90, 58, 32);
    hg.addColorStop(0, skinHi);
    hg.addColorStop(0.55, skin);
    hg.addColorStop(1, skinLo);
    rndRect(68, 38, 44, 48, 10);
    ctx.fillStyle = hg;
    ctx.fill();
    ctx.strokeStyle = "rgba(0,0,0,0.25)";
    ctx.lineWidth = 1;
    ctx.stroke();

    ctx.fillStyle = hair;
    rndRect(63, 26, 54, 18, 4);
    ctx.fill();
    ctx.beginPath();
    ctx.moveTo(62, 42);
    ctx.quadraticCurveTo(70, 50, 90, 48);
    ctx.quadraticCurveTo(110, 46, 118, 38);
    ctx.lineTo(118, 30);
    ctx.lineTo(62, 28);
    ctx.closePath();
    ctx.fill();
    ctx.strokeStyle = hairHi;
    ctx.lineWidth = 1.2;
    ctx.beginPath();
    ctx.moveTo(66, 32);
    ctx.quadraticCurveTo(90, 36, 112, 30);
    ctx.stroke();

    ctx.strokeStyle = "rgba(40,25,15,0.85)";
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.moveTo(76, 52);
    ctx.quadraticCurveTo(80, 48, 86, 50);
    ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(94, 50);
    ctx.quadraticCurveTo(100, 48, 104, 52);
    ctx.stroke();

    var eyeY = 56;
    var eyeH = 11 * blinkOpen;
    if (eyeH < 1.5) eyeH = 1.5;
    function drawEye(ex) {
      var eg = ctx.createRadialGradient(ex - 2, eyeY - 2, 0, ex, eyeY, 9);
      eg.addColorStop(0, "#ffffff");
      eg.addColorStop(0.85, "#e8e8f0");
      eg.addColorStop(1, "#c8c8d8");
      ctx.fillStyle = eg;
      ctx.beginPath();
      ctx.ellipse(ex, eyeY, 7, eyeH, 0, 0, Math.PI * 2);
      ctx.fill();
      ctx.strokeStyle = "rgba(0,0,0,0.2)";
      ctx.lineWidth = 0.8;
      ctx.stroke();
      if (blinkOpen > 0.35) {
        ctx.fillStyle = "#0a0c18";
        ctx.beginPath();
        ctx.arc(ex + 0.8, eyeY + 0.5, 3.2, 0, Math.PI * 2);
        ctx.fill();
        ctx.fillStyle = "rgba(255,255,255,0.95)";
        ctx.beginPath();
        ctx.arc(ex + 2.2, eyeY - 1.5, 1.1, 0, Math.PI * 2);
        ctx.fill();
      }
    }
    drawEye(82);
    drawEye(98);

    ctx.strokeStyle = "rgba(92,58,34,0.9)";
    ctx.lineWidth = 1.2;
    ctx.beginPath();
    ctx.moveTo(82, 76);
    ctx.quadraticCurveTo(90, 82, 98, 76);
    ctx.stroke();

    ctx.fillStyle = "#b01010";
    ctx.beginPath();
    ctx.arc(109, 61, 5.5, 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = "#ff4444";
    ctx.lineWidth = 1;
    ctx.stroke();
    ctx.fillStyle = "rgba(255,80,80,0.6)";
    ctx.beginPath();
    ctx.arc(107.5, 59.5, 1.8, 0, Math.PI * 2);
    ctx.fill();

    var ng = ctx.createLinearGradient(84, 86, 96, 100);
    ng.addColorStop(0, skinHi);
    ng.addColorStop(1, skinLo);
    rndRect(84, 86, 12, 14, 3);
    ctx.fillStyle = ng;
    ctx.fill();

    var vg = ctx.createLinearGradient(58, 100, 122, 170);
    vg.addColorStop(0, vestMid);
    vg.addColorStop(0.5, vest);
    vg.addColorStop(1, vestEdge);
    rndRect(58, 100, 64, 72, 8);
    ctx.fillStyle = vg;
    ctx.fill();
    ctx.strokeStyle = "rgba(255,60,40,0.35)";
    ctx.lineWidth = 1;
    ctx.stroke();

    ctx.fillStyle = "rgba(0,0,0,0.35)";
    ctx.fillRect(60, 102, 14, 68);
    ctx.fillRect(106, 102, 14, 68);
    ctx.fillStyle = "rgba(255,255,255,0.06)";
    ctx.fillRect(90, 104, 2, 64);

    ctx.fillStyle = vestHi;
    ctx.fillRect(62, 108, 56, 9);
    ctx.strokeStyle = "rgba(0,0,0,0.4)";
    ctx.strokeRect(72, 118, 16, 22);
    ctx.fillStyle = "#0a0c12";
    ctx.fillRect(73, 119, 14, 20);
    ctx.fillStyle = "rgba(0,255,120,0.15)";
    ctx.fillRect(75, 122, 10, 3);
    ctx.fillRect(75, 128, 8, 2);

    ctx.fillStyle = "#FF2200";
    ctx.font = "bold 10px system-ui,sans-serif";
    ctx.textAlign = "center";
    ctx.fillText("CC", 90, 141);

    var padG = ctx.createLinearGradient(50, 104, 66, 122);
    padG.addColorStop(0, "#2a3550");
    padG.addColorStop(1, "#121820");
    ctx.fillStyle = padG;
    rndRect(50, 102, 16, 20, 3);
    ctx.fill();
    rndRect(114, 102, 16, 20, 3);
    ctx.fill();
    ctx.strokeStyle = "rgba(255,255,255,0.12)";
    ctx.lineWidth = 1;
    ctx.strokeRect(51, 103, 14, 18);
    ctx.strokeRect(115, 103, 14, 18);

    ctx.strokeStyle = "#3d2818";
    ctx.lineWidth = 2.5;
    ctx.beginPath();
    ctx.moveTo(58, 158);
    ctx.lineTo(122, 158);
    ctx.stroke();
    ctx.fillStyle = "#6a4a28";
    ctx.beginPath();
    ctx.rect(86, 154, 8, 6);
    ctx.fill();

    var tabletGlow = 0.5 + 0.5 * Math.sin(now / 380);
    var armG = ctx.createLinearGradient(36, 110, 48, 150);
    armG.addColorStop(0, skinHi);
    armG.addColorStop(1, skinLo);
    ctx.fillStyle = armG;
    ctx.fillRect(38, 112, 12, 36);
    ctx.fillRect(32, 106, 24, 30);
    ctx.fillStyle = glove;
    rndRect(28, 130, 20, 16, 3);
    ctx.fill();

    ctx.fillStyle = "#050508";
    ctx.fillRect(22, 94, 30, 38);
    ctx.strokeStyle = "#333";
    ctx.lineWidth = 1.2;
    ctx.strokeRect(22.5, 94.5, 29, 37);
    var sg = ctx.createLinearGradient(24, 96, 48, 132);
    sg.addColorStop(0, "rgba(50,140,255," + tabletGlow + ")");
    sg.addColorStop(0.4, "rgba(30,200,255," + (tabletGlow * 0.85) + ")");
    sg.addColorStop(1, "rgba(10,80,180," + (tabletGlow * 0.5) + ")");
    ctx.fillStyle = sg;
    ctx.fillRect(25, 97, 24, 32);
    ctx.strokeStyle = "rgba(255,255,255,0.25)";
    for (var li = 0; li < 5; li++) {
      ctx.beginPath();
      ctx.moveTo(26, 101 + li * 6);
      ctx.lineTo(48, 101 + li * 6);
      ctx.stroke();
    }
    ctx.fillStyle = "rgba(255,255,255,0.4)";
    ctx.fillRect(28, 100, 8, 2);

    var ryLift = typing ? -10 : 0;
    var rg = ctx.createLinearGradient(122, 112, 134, 160);
    rg.addColorStop(0, skinHi);
    rg.addColorStop(1, skinLo);
    ctx.fillStyle = rg;
    ctx.fillRect(124, 112, 10, 34);
    ctx.fillRect(126, 138 + ryLift, 12, 14);
    ctx.fillStyle = glove;
    rndRect(122, 148 + ryLift, 18, 14, 2);
    ctx.fill();

    var pg = ctx.createLinearGradient(70, 172, 88, 224);
    pg.addColorStop(0, pantsHi);
    pg.addColorStop(1, pants);
    rndRect(70, 172, 18, 52, 4);
    ctx.fillStyle = pg;
    ctx.fill();
    rndRect(92, 172, 18, 52, 4);
    ctx.fill();
    ctx.strokeStyle = "rgba(0,0,0,0.35)";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(79, 176);
    ctx.lineTo(77, 218);
    ctx.moveTo(101, 176);
    ctx.lineTo(103, 218);
    ctx.stroke();

    var bg = ctx.createLinearGradient(68, 218, 90, 234);
    bg.addColorStop(0, bootHi);
    bg.addColorStop(1, boot);
    ctx.fillStyle = bg;
    rndRect(67, 216, 24, 16, 3);
    ctx.fill();
    rndRect(89, 216, 24, 16, 3);
    ctx.fill();
    ctx.fillStyle = "rgba(255,255,255,0.08)";
    ctx.fillRect(72, 220, 14, 3);
    ctx.fillRect(94, 220, 14, 3);

    ctx.restore();

    headTilt = Math.sin(now / 1000) * 0.032;
    if (now >= nextBlink) {
      blinkOpen = 0.12;
      nextBlink = now + 200 + Math.random() * 5000;
    } else if (blinkOpen < 1) {
      blinkOpen = Math.min(1, blinkOpen + 0.16);
    }
  }

  var typing = false;
  var nameInput = document.getElementById("cmdrName");
  var charStage = document.getElementById("charStage");
  nameInput.addEventListener("focus", function() {
    typing = true;
    charStage.classList.add("typing");
  });
  nameInput.addEventListener("blur", function() {
    if (!nameInput.value) {
      typing = false;
      charStage.classList.remove("typing");
    }
  });
  nameInput.addEventListener("input", function() {
    typing = true;
    charStage.classList.add("typing");
  });

  function charLoop(now) {
    drawCharacter(now);
    requestAnimationFrame(charLoop);
  }
  requestAnimationFrame(charLoop);

  function connectBridge() {
    if (typeof qt === "undefined" || !qt.webChannelTransport) return;
    new QWebChannel(qt.webChannelTransport, function(channel) {
      window.pybridge = channel.objects.pybridge;
    });
  }
  if (document.readyState === "complete") connectBridge();
  else window.addEventListener("load", connectBridge);

  function doStart() {
    var name = (nameInput.value || "").trim() || "Commander";
    if (window.pybridge && window.pybridge.startMission) {
      window.pybridge.startMission(name);
    }
  }
  document.getElementById("startBtn").addEventListener("click", doStart);
  nameInput.addEventListener("keydown", function(e) {
    if (e.key === "Enter") { e.preventDefault(); doStart(); }
  });
})();
</script>
</body>
</html>
"""


class _MainMenuBridge(QObject):
    """JS calls pybridge.startMission(name) via QWebChannel."""

    def __init__(self, on_start: Callable[[str], None]) -> None:
        super().__init__()
        self._on_start = on_start

    @pyqtSlot(str)
    def startMission(self, name: str) -> None:
        n = (name or "").strip() or "Commander"
        if self._on_start is not None:
            self._on_start(n)


class MainMenuScreen(QWidget):
    """Full-screen WebEngine main menu with canvas character, particles, and bridge."""

    startRequested = pyqtSignal(str)

    def __init__(
        self,
        on_start: Optional[Callable[[str], None]] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._on_start = on_start

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self._view = QWebEngineView(self)
        ws = self._view.settings()
        ws.setAttribute(QWebEngineSettings.WebAttribute.JavascriptEnabled, True)
        ws.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls, True)

        self._bridge = _MainMenuBridge(self._emit_start)
        self._channel = QWebChannel(self)
        self._channel.registerObject("pybridge", self._bridge)
        self._view.page().setWebChannel(self._channel)

        headlines = [
            "\u26a0 HARYANA: Acid attack reported in Rohtak \u2014 victim critical",
            "\U0001f534 DELHI: Cybercrime cases surge 43% this quarter",
            "\u26a0 UP: 3 missing children cases filed in Lucknow today",
            "\U0001f534 MUMBAI: Human trafficking ring busted \u2014 12 arrested",
            "\u26a0 RAJASTHAN: Farmer protests turn violent near Jaipur",
            "\U0001f534 INDIA: NCRB reports 15% rise in crimes against women",
            "\u26a0 HARYANA: Road rage incident leaves 2 injured in Ambala",
            "\U0001f534 PUNJAB: Drug smuggling case \u2014 police seize 40kg heroin",
            "\u26a0 BENGAL: Communal tension reported in 3 districts",
            "\U0001f534 CHENNAI: Corporate fraud case \u2014 Rs 200 crore scam exposed",
        ]
        html = _MAIN_MENU_HTML_TEMPLATE.replace(
            "__HEADLINES_JSON__",
            json.dumps(headlines),
        )
        self._view.setHtml(html, QUrl("http://crisis.local/mainmenu"))

        layout.addWidget(self._view)
        self.startRequested.connect(self._handle_start_signal)

    def _emit_start(self, name: str) -> None:
        self.startRequested.emit(name)

    def _handle_start_signal(self, name: str) -> None:
        if self._on_start is not None:
            self._on_start(name)
