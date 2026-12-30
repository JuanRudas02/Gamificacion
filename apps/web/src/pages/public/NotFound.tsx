import { Link } from "react-router-dom";
import { Logo, Sticker } from "@/components/racha";
import { Button } from "@/components/ui/button";

const MISSING = { name: "Página perdida", icon: "map", rarity: "common", metric: "event_count", bonus_points: 0, earned_at: null, progress: 0 } as const;

export default function NotFound() {
  return (
    <div className="flex min-h-dvh flex-col px-5 py-6 sm:px-10">
      <Link to="/" className="w-fit rounded-sm" aria-label="Racha, ir a la portada"><Logo /></Link>
      <main className="mx-auto flex max-w-3xl flex-1 flex-col items-center justify-center gap-10 py-10 sm:flex-row sm:gap-14">
        <div className="w-44 -rotate-3 sm:w-56"><Sticker badge={MISSING} number={404} /></div>
        <div className="text-center sm:text-left">
          <h1 className="text-5xl leading-[0.95] sm:text-6xl">Esta lámina no existe</h1>
          <p className="mt-3 max-w-[38ch] text-lg text-muted-foreground">La página cambió de lugar o el enlace quedó incompleto.</p>
          <Button asChild size="lg" className="mt-6"><Link to="/">Volver a la portada</Link></Button>
        </div>
      </main>
    </div>
  );
}
