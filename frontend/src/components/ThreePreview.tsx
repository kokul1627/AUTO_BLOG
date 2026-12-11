import { useEffect, useRef } from "react";
import * as THREE from "three";
import { resolveMediaUrl } from "../api";

interface ThreePreviewProps {
  title: string;
  heroUrl: string | null;
  paragraphs: string[];
  wordCount: number;
  imageCount: number;
}

function wrapLines(ctx: CanvasRenderingContext2D, text: string, maxWidth: number): string[] {
  const words = text.replace(/^#+\s*/, "").split(/\s+/);
  const lines: string[] = [];
  let current = "";
  for (const w of words) {
    const test = current ? `${current} ${w}` : w;
    if (ctx.measureText(test).width > maxWidth) {
      if (current) lines.push(current);
      current = w;
    } else {
      current = test;
    }
  }
  if (current) lines.push(current);
  return lines;
}

/**
 * Interactive 3D Newspaper / Magazine Card preview powered by Three.js.
 * Renders real article headlines, 2-column body text, and the actual hero image.
 */
export function ThreePreview({ title, heroUrl, paragraphs, wordCount, imageCount }: ThreePreviewProps) {
  const mountRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const container = mountRef.current;
    if (!container) return;

    const width = container.clientWidth || 720;
    const height = 440;

    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x0f172a);

    const camera = new THREE.PerspectiveCamera(40, width / height, 0.1, 100);
    camera.position.set(0, 0.1, 3.85);

    const renderer = new THREE.WebGLRenderer({ antialias: true });
    renderer.setSize(width, height);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    container.innerHTML = "";
    container.appendChild(renderer.domElement);

    scene.add(new THREE.AmbientLight(0xffffff, 0.9));
    const dirLight = new THREE.DirectionalLight(0xffffff, 0.85);
    dirLight.position.set(3, 5, 4);
    scene.add(dirLight);

    const canvas = document.createElement("canvas");
    canvas.width = 1024;
    canvas.height = 1365;
    const ctx = canvas.getContext("2d");

    const drawPage = (heroImg?: HTMLImageElement) => {
      if (!ctx) return;
      ctx.fillStyle = "#faf8f5";
      ctx.fillRect(0, 0, canvas.width, canvas.height);

      // Masthead
      ctx.fillStyle = "#0f172a";
      ctx.fillRect(48, 44, 928, 7);
      ctx.font = "bold 28px Georgia, serif";
      ctx.fillText("AUTOBLOG AI  •  NEWSPAPER EDITION", 52, 92);
      ctx.fillRect(48, 110, 928, 2);

      // Title
      ctx.font = "bold 40px Georgia, serif";
      const titleLines = wrapLines(ctx, title, 920).slice(0, 3);
      let y = 166;
      for (const l of titleLines) {
        ctx.fillText(l, 52, y);
        y += 48;
      }

      // Hero Image Area
      const heroY = y + 16;
      const heroW = 920;
      const heroH = 340;
      if (heroImg) {
        const scale = Math.max(heroW / heroImg.width, heroH / heroImg.height);
        const dw = heroImg.width * scale;
        const dh = heroImg.height * scale;
        ctx.save();
        ctx.beginPath();
        ctx.rect(52, heroY, heroW, heroH);
        ctx.clip();
        ctx.drawImage(heroImg, 52 + (heroW - dw) / 2, heroY + (heroH - dh) / 2, dw, dh);
        ctx.restore();
      } else {
        ctx.fillStyle = "#e2e8f0";
        ctx.fillRect(52, heroY, heroW, heroH);
        ctx.fillStyle = "#475569";
        ctx.font = "22px sans-serif";
        ctx.fillText(heroUrl ? "Loading Hero Image..." : "Place a Hero Image to preview here", 310, heroY + 178);
      }

      // Real 2-Column Article Text
      const bodyStartY = heroY + heroH + 44;
      const colW = 440;
      const colXs = [52, 532];
      let colIdx = 0;
      let cy = bodyStartY;

      ctx.fillStyle = "#1e293b";
      for (const para of paragraphs) {
        if (colIdx > 1) break;
        const isHeading = para.trim().startsWith("#");
        ctx.font = isHeading ? "bold 24px Inter, sans-serif" : "20px Georgia, serif";
        const wrapped = wrapLines(ctx, para, colW);
        for (const line of wrapped) {
          if (cy > 1285) {
            colIdx += 1;
            cy = bodyStartY;
            if (colIdx > 1) break;
          }
          ctx.fillText(line, colXs[colIdx], cy);
          cy += isHeading ? 30 : 27;
        }
        cy += 16;
      }

      // Footer
      ctx.fillStyle = "#475569";
      ctx.font = "18px Inter, sans-serif";
      ctx.fillText(`${wordCount} words  •  ${imageCount} placed image(s)`, 52, 1332);
    };

    drawPage();
    const pageTexture = new THREE.CanvasTexture(canvas);
    pageTexture.colorSpace = THREE.SRGBColorSpace;
    pageTexture.anisotropy = 8;

    if (heroUrl) {
      const img = new Image();
      img.crossOrigin = "anonymous";
      img.onload = () => {
        drawPage(img);
        pageTexture.needsUpdate = true;
      };
      img.src = resolveMediaUrl(heroUrl);
    }

    const pageGeo = new THREE.BoxGeometry(2.55, 3.4, 0.05);
    const sideMat = new THREE.MeshStandardMaterial({ color: 0xe2e8f0 });
    const frontMat = new THREE.MeshStandardMaterial({ map: pageTexture });
    const pageMesh = new THREE.Mesh(pageGeo, [sideMat, sideMat, sideMat, sideMat, frontMat, sideMat]);
    scene.add(pageMesh);

    let isDragging = false;
    let prevX = 0;
    let prevY = 0;
    let targetRotY = -0.12;
    let targetRotX = 0.04;

    const onDown = (e: PointerEvent) => {
      isDragging = true;
      prevX = e.clientX;
      prevY = e.clientY;
    };
    const onMove = (e: PointerEvent) => {
      if (!isDragging) return;
      targetRotY += (e.clientX - prevX) * 0.008;
      targetRotX += (e.clientY - prevY) * 0.008;
      prevX = e.clientX;
      prevY = e.clientY;
    };
    const onUp = () => {
      isDragging = false;
    };
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      camera.position.z = Math.min(6.5, Math.max(2.2, camera.position.z + e.deltaY * 0.003));
    };

    const dom = renderer.domElement;
    dom.addEventListener("pointerdown", onDown);
    dom.addEventListener("wheel", onWheel, { passive: false });
    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);

    let animId = 0;
    const animate = () => {
      animId = requestAnimationFrame(animate);
      pageMesh.rotation.y += (targetRotY - pageMesh.rotation.y) * 0.1;
      pageMesh.rotation.x += (targetRotX - pageMesh.rotation.x) * 0.1;
      renderer.render(scene, camera);
    };
    animate();

    return () => {
      cancelAnimationFrame(animId);
      dom.removeEventListener("pointerdown", onDown);
      dom.removeEventListener("wheel", onWheel);
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
      renderer.dispose();
    };
  }, [title, heroUrl, paragraphs, wordCount, imageCount]);

  return (
    <div className="three-preview-wrap">
      <div className="three-preview-hint">🧊 3D Newspaper Preview (drag to rotate • scroll to zoom)</div>
      <div ref={mountRef} className="three-canvas-host" />
    </div>
  );
}
