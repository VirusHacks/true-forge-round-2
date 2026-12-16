"use client";

// The story of one bill, told by scrolling. Each scene is one file; this one holds the menu and the scroll itself.
import Lenis from "lenis";
import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import Link from "next/link";
import { useEffect } from "react";
import "@/app/styles/landing.css";
import { BrandMark } from "@/components/icons";
import Opening from "./Opening";
import Waiting from "./Waiting";
import Files from "./Files";
import Agents from "./Agents";
import Turn from "./Turn";
import Working from "./Working";
import Refusals from "./Refusals";
import Approve from "./Approve";
import Inside from "./Inside";
import Measured from "./Measured";
import Close from "./Close";
import { calm } from "./scene";

export default function Landing() {
  useEffect(() => {
    if (calm()) return;
    const lenis = new Lenis({ autoRaf: false, lerp: 0.13, anchors: true }), tick = (t: number) => lenis.raf(t * 1000);
    lenis.on("scroll", ScrollTrigger.update); gsap.ticker.add(tick);
    return () => { gsap.ticker.remove(tick); lenis.destroy(); };
  }, []);
  return (
    <div className="lp">
      <header className="band lp-band">
        <div className="lp-band-in">
          <Link href="/" className="band-brand"><BrandMark />Close Desk</Link>
          <nav aria-label="Main"><Link href="/how">How it works</Link><Link href="/sample-audit">See a finished review</Link><Link className="lp-btn sm" href="/review">Start a review</Link></nav>
        </div>
      </header>
      <main id="main" tabIndex={-1}>
        <Opening />
        <Waiting />
        <Files />
        <Agents />
        <Turn />
        <Working />
        <Refusals />
        <Approve />
        <Inside />
        <Measured />
        <Close />
      </main>
    </div>
  );
}
