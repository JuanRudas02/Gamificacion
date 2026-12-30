import {
  Activity, AlarmClock, Award, BadgeCheck, BadgeDollarSign, Banknote, BarChart3, Bike, Bolt, BookOpen, Briefcase,
  Cake, Calendar, CalendarCheck, CalendarDays, CalendarOff, Camera, ChartLine, CircleDollarSign, Clapperboard, Clock, Coffee, Coins,
  CreditCard, Crown, Dumbbell, FileCheck, FileSignature, FileText, Flag, Flame, Gamepad2, Gem, Gift, Goal, GraduationCap, Handshake,
  Headphones, Heart, House, Lightbulb, Mail, Map, MapPin, Medal, MessageCircle, Mountain, Music, PartyPopper, Percent, Phone, PhoneCall, Pizza,
  Plane, Rocket, Search, Send, Shield, Shirt, ShoppingBag, Sparkles, Sprout, Star, Sun, Swords, Target, Ticket, Timer,
  TreePalm, TrendingUp, Trophy, UserPlus, Users, Utensils, Wallet, Zap,
  type LucideIcon, type LucideProps,
} from "lucide-react";

/** Importaciones con nombre a propósito: así el paquete final sólo lleva estos iconos. */
const ICONS: Record<string, LucideIcon> = {
  activity: Activity, "alarm-clock": AlarmClock, award: Award, "badge-check": BadgeCheck, "badge-dollar-sign": BadgeDollarSign,
  banknote: Banknote, "bar-chart-3": BarChart3, bike: Bike, bolt: Bolt, "book-open": BookOpen, briefcase: Briefcase, cake: Cake,
  calendar: Calendar, "calendar-check": CalendarCheck, "calendar-days": CalendarDays, "calendar-off": CalendarOff, camera: Camera,
  "chart-line": ChartLine, "circle-dollar-sign": CircleDollarSign, clapperboard: Clapperboard, clock: Clock, coffee: Coffee,
  coins: Coins, "credit-card": CreditCard, crown: Crown, dumbbell: Dumbbell, "file-check": FileCheck, "file-signature": FileSignature,
  "file-text": FileText, flag: Flag, flame: Flame, "gamepad-2": Gamepad2, gem: Gem, gift: Gift, goal: Goal,
  "graduation-cap": GraduationCap, handshake: Handshake, headphones: Headphones, heart: Heart, house: House,
  lightbulb: Lightbulb, mail: Mail, map: Map, "map-pin": MapPin, medal: Medal, "message-circle": MessageCircle, mountain: Mountain,
  music: Music, "party-popper": PartyPopper, percent: Percent, phone: Phone, "phone-call": PhoneCall, pizza: Pizza, plane: Plane,
  rocket: Rocket, search: Search, send: Send, shield: Shield, shirt: Shirt, "shopping-bag": ShoppingBag, sparkles: Sparkles, sprout: Sprout,
  star: Star, sun: Sun, swords: Swords, target: Target, ticket: Ticket, timer: Timer, palmtree: TreePalm, "trending-up": TrendingUp, trophy: Trophy,
  "user-plus": UserPlus, users: Users, utensils: Utensils, wallet: Wallet, zap: Zap,
};

/** Para selectores de icono en administración. */
export const iconNames = Object.keys(ICONS);

/** Acepta "calendar-check", "CalendarCheck" o "calendar_check". */
const normalize = (name: string) =>
  name
    .trim()
    .replace(/([a-z])([A-Z0-9])/g, "$1-$2")
    .replace(/[_\s]+/g, "-")
    .toLowerCase();

export function Icon({ name, ...props }: { name: string } & Omit<LucideProps, "name">) {
  const Glyph = ICONS[normalize(name)] ?? Award;
  return <Glyph aria-hidden="true" {...props} />;
}
