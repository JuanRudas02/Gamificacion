import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import {
  BarChart3, BookImage, BookOpen, Gift, House, LogOut, Menu, Plug, Shapes, SlidersHorizontal, Target, Trophy, Tv, Users,
  type LucideIcon,
} from "lucide-react";
import { Jersey, Logo } from "@/components/racha";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import type { Me, Role } from "@/lib/api/types";
import { cn } from "@/lib/utils";

interface NavItem { to: string; label: string; icon: LucideIcon; end?: boolean }

const PLAY: NavItem[] = [
  { to: "/app", label: "Inicio", icon: House, end: true },
  { to: "/app/ranking", label: "Ranking", icon: Trophy },
  { to: "/app/misiones", label: "Misiones", icon: Target },
  { to: "/app/album", label: "Álbum", icon: BookImage },
  { to: "/app/premios", label: "Premios", icon: Gift },
];
const ADMIN: NavItem[] = [
  { to: "/app/admin", label: "Resumen", icon: BarChart3, end: true },
  { to: "/app/admin/equipo", label: "Equipo", icon: Users },
  { to: "/app/admin/reglas", label: "Reglas", icon: SlidersHorizontal },
  { to: "/app/admin/juego", label: "Juego y canjes", icon: Shapes },
  { to: "/app/admin/integraciones", label: "Integraciones", icon: Plug },
];
const ROLE: Record<Role, string> = { owner: "Dirección", manager: "Líder", player: "Equipo comercial" };

/** Pestaña de álbum: la activa toma el color de la página y se une a ella. */
function SideLink({ to, label, icon: Glyph, end }: NavItem) {
  return (
    <NavLink
      to={to}
      end={end}
      className={({ isActive }) =>
        cn(
          "flex h-11 items-center gap-3 rounded-l-lg pl-4 pr-3 font-semibold transition-colors focus-visible:ring-mango focus-visible:ring-offset-0",
          isActive ? "bg-background text-foreground" : "text-white/80 hover:bg-white/10 hover:text-white",
        )
      }
    >
      <Glyph aria-hidden="true" className="size-5 shrink-0" />
      {label}
    </NavLink>
  );
}

function MenuLink({ to, label, icon: Glyph, end, onNavigate }: NavItem & { onNavigate: () => void }) {
  return (
    <NavLink
      to={to}
      end={end}
      onClick={onNavigate}
      className={({ isActive }) =>
        cn("flex h-12 items-center gap-3 rounded-md px-3 font-semibold", isActive ? "bg-primary text-white" : "hover:bg-muted")
      }
    >
      <Glyph aria-hidden="true" className="size-5 shrink-0" />
      {label}
    </NavLink>
  );
}

function DemoBar({ onLogout }: { onLogout: () => void | Promise<void> }) {
  const navigate = useNavigate();
  return (
    <section aria-label="Aviso de la demo" className="flex flex-wrap items-center justify-center gap-x-4 gap-y-1 bg-mango px-4 py-2 text-sm font-medium text-mango-foreground">
      <span>Estás en una demo: el equipo y las ventas son ficticios y se borran en 24 horas.</span>
      <button
        type="button"
        className="font-bold underline underline-offset-4"
        onClick={async () => {
          await onLogout();
          navigate("/crear");
        }}
      >
        Crear mi cuenta
      </button>
    </section>
  );
}

export interface AppShellProps { me: Me; onLogout: () => void | Promise<void> }

export function AppShell({ me, onLogout }: AppShellProps) {
  const [open, setOpen] = useState(false);
  const { pathname } = useLocation();
  const manages = me.member.role !== "player";
  const close = () => setOpen(false);

  // Con llaves: en navegadores recientes scrollTo devuelve una promesa y React la tomaría por limpieza.
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [pathname]);

  return (
    <div className="min-h-dvh lg:pl-60">
      <a href="#contenido" className="sr-only z-50 rounded-md bg-mango px-4 py-2 font-semibold focus:not-sr-only focus:fixed focus:left-4 focus:top-4">
        Saltar al contenido
      </a>

      <aside className="fixed inset-y-0 left-0 z-30 hidden w-60 flex-col overflow-y-auto bg-primary text-white lg:flex">
        <Link to="/app" className="mx-5 mb-7 mt-6 w-fit rounded-sm focus-visible:ring-mango focus-visible:ring-offset-0">
          <Logo className="text-white [--logo-letter:#0A4D52]" />
        </Link>
        <nav aria-label="Principal" className="flex flex-1 flex-col gap-1 pl-3">
          {PLAY.map((item) => <SideLink key={item.to} {...item} />)}
          <SideLink to="/app/arena" label="Arena para la TV" icon={Tv} />
          {manages && (
            <>
              <p className="mb-1 mt-6 pl-4 text-sm font-medium text-white/65">Administrar</p>
              {ADMIN.map((item) => <SideLink key={item.to} {...item} />)}
            </>
          )}
          <SideLink to="/guia" label="Guía de uso" icon={BookOpen} />
        </nav>
        <div className="mt-6 flex items-center gap-3 border-t border-white/15 px-4 py-4">
          <Jersey name={me.member.name} color="#FFC21A" size={40} />
          <div className="min-w-0 flex-1 leading-tight">
            <p className="truncate font-semibold">{me.member.name}</p>
            <p className="truncate text-sm text-white/70">{me.org.name}</p>
          </div>
          <button
            type="button"
            onClick={() => void onLogout()}
            aria-label="Cerrar sesión"
            title="Cerrar sesión"
            className="grid size-10 shrink-0 place-items-center rounded-md text-white/75 hover:bg-white/10 hover:text-white focus-visible:ring-mango focus-visible:ring-offset-0"
          >
            <LogOut className="size-5" />
          </button>
        </div>
      </aside>

      <header className="sticky top-0 z-30 flex h-14 items-center justify-between bg-primary px-4 text-white lg:hidden">
        <Link to="/app" aria-label="Racha, ir al inicio">
          <Logo className="text-xl text-white [--logo-letter:#0A4D52]" />
        </Link>
        <button type="button" aria-label="Abrir menú" onClick={() => setOpen(true)} className="-mr-2 grid size-11 place-items-center rounded-md">
          <Menu className="size-6" />
        </button>
      </header>

      {me.org.is_demo && <DemoBar onLogout={onLogout} />}

      <main id="contenido" className="mx-auto w-full max-w-6xl px-4 pb-28 pt-6 sm:px-6 lg:px-10 lg:pb-16 lg:pt-10">
        <Outlet />
      </main>

      <nav aria-label="Principal" className="fixed inset-x-0 bottom-0 z-30 grid grid-cols-5 border-t bg-card pb-[env(safe-area-inset-bottom)] lg:hidden">
        {PLAY.map(({ to, label, icon: Glyph, end }) => (
          <NavLink
            key={to}
            to={to}
            end={end}
            className={({ isActive }) =>
              cn(
                "flex h-16 flex-col items-center justify-center gap-1 border-t-[3px] text-[0.8125rem] font-semibold focus-visible:ring-inset focus-visible:ring-offset-0",
                isActive ? "border-primary text-primary" : "border-transparent text-muted-foreground",
              )
            }
          >
            <Glyph aria-hidden="true" className="size-[1.375rem]" />
            {label}
          </NavLink>
        ))}
      </nav>

      <Sheet open={open} onOpenChange={setOpen}>
        <SheetContent side="right" className="flex w-[min(20rem,88vw)] flex-col gap-1 overflow-y-auto bg-card">
          <SheetHeader className="mb-4 flex-row items-center gap-3 space-y-0 text-left">
            <Jersey name={me.member.name} color="#FFC21A" size={48} />
            <div className="min-w-0">
              <SheetTitle className="truncate leading-tight">{me.member.name}</SheetTitle>
              <SheetDescription className="truncate">{ROLE[me.member.role]}, {me.org.name}</SheetDescription>
            </div>
          </SheetHeader>
          <MenuLink to="/app/arena" label="Arena para la TV" icon={Tv} onNavigate={close} />
          {manages && (
            <nav aria-label="Administrar" className="mt-4 border-t pt-4">
              <p className="mb-1 px-3 text-sm font-medium text-muted-foreground">Administrar</p>
              {ADMIN.map((item) => <MenuLink key={item.to} {...item} onNavigate={close} />)}
            </nav>
          )}
          <MenuLink to="/guia" label="Guía de uso" icon={BookOpen} onNavigate={close} />
          <Button variant="outline" className="mt-auto" onClick={() => void onLogout()}>
            <LogOut /> Cerrar sesión
          </Button>
        </SheetContent>
      </Sheet>
    </div>
  );
}
