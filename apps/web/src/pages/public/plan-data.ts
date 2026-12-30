/** Planes publicados. Las cifras y su porqué están en docs/planes.md: se cambian en ambos sitios. */
export interface Plan {
  name: string;
  phrase: string;
  /** Pesos colombianos al mes, antes de impuestos. */
  cop: number;
  usd: number;
  sellers: string;
  connections: string;
  extras: string[];
  action: string;
  featured?: boolean;
}

export const PLANS: Plan[] = [
  {
    name: "Gratis",
    phrase: "Para probar el juego con un equipo pequeño.",
    cop: 0,
    usd: 0,
    sellers: "Hasta 3 vendedores",
    connections: "1 conexión",
    extras: ["Guía de uso paso a paso", "Sin fecha de vencimiento"],
    action: "Crear cuenta",
  },
  {
    name: "Equipo",
    phrase: "Para que cada venta se note el mismo día.",
    cop: 149_000,
    usd: 45,
    sellers: "Hasta 10 vendedores",
    connections: "2 conexiones",
    extras: ["1 hora contigo para dejarlo andando", "Ayuda por chat"],
    action: "Probar 30 días",
    featured: true,
  },
  {
    name: "Liga",
    phrase: "Para varios equipos o sedes en un solo marcador.",
    cop: 390_000,
    usd: 115,
    sellers: "Hasta 30 vendedores",
    connections: "Todas las conexiones",
    extras: ["3 horas de arranque con tus líderes", "Una revisión de resultados al mes"],
    action: "Probar 30 días",
  },
  {
    name: "Empresa",
    phrase: "Para conectar Racha a tus propios sistemas.",
    cop: 990_000,
    usd: 290,
    sellers: "Hasta 100 vendedores",
    connections: "Todas las conexiones",
    extras: ["8 horas de arranque con tu equipo técnico", "Ayuda para integrar la API", "El primer mes se abona si contratas el año"],
    action: "Empezar",
  },
];

export const IN_EVERY_PLAN = [
  "Puntos, rachas, niveles y ranking por persona y por equipo",
  "Misiones, álbum de láminas y premios canjeables",
  "Avisos por Telegram",
  "La Arena para la TV",
  "Panel de gerencia y reglas a tu medida",
  "GoHighLevel, n8n, Zapier, Make, HubSpot, Pipedrive y API",
];

export const PLAN_FAQ: [string, string][] = [
  ["¿Quién cuenta como vendedor?", "Cada persona activa con el rol Vendedor. Dirección, líderes y pantallas no cuentan. Si alguien se va, lo desactivas y liberas el cupo."],
  ["¿Qué pasa al terminar los 30 días?", "Con 3 vendedores o menos sigues gratis. Con más, eliges un plan. No pedimos tarjeta y no borramos tus datos."],
  ["Vendo por WhatsApp. ¿Me sirve?", "Sí, si registras la venta en un CRM o una hoja de cálculo que se conecte con n8n, Zapier o Make; también puede registrarla un líder. Racha no lee tus chats. Esas herramientas pueden tener costo propio."],
  ["¿Un líder puede ver sólo a su equipo?", "Todavía no: hoy un líder ve toda la empresa. El vendedor no entra al panel de administración, pero sí ve el ranking."],
];
