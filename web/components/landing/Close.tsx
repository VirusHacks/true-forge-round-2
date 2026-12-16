// The back cover: the cloth again, and the way into the desk.
import Link from "next/link";

export default function Close() {
  return (
    <section className="lp-close" aria-labelledby="lp-close-h">
      <div className="lp-close-in">
        <h2 id="lp-close-h">Bring a year of bills.</h2>
        <p>Close Desk reads the papers behind them, works out every rupee, shows the proof, and waits for you to approve.</p>
        <div className="lp-go"><Link className="lp-btn" href="/review">Start a review</Link><Link className="lp-link" href="/sample-audit">See a finished review</Link><Link className="lp-link" href="/how">How it works</Link></div>
      </div>
      <footer className="lp-close-foot"><span>Payments and filings in this desk are simulated. All the data in the samples is made up.</span><Link href="/login">Sign in</Link></footer>
    </section>
  );
}
