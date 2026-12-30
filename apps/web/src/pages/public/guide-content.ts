/** Texto de la guía de uso. Los nombres entre «» son los que se ven en pantalla: si cambian allá, cambian aquí. */
export interface GuideSection {
  title: string;
  intro?: string;
  steps?: string[];
  notes?: string[];
}
export type Audience = "direccion" | "lider" | "vendedor";

export const AUDIENCES: { id: Audience; label: string; lead: string; sections: GuideSection[] }[] = [
  {
    id: "direccion",
    label: "Dirección",
    lead: "Creaste la cuenta de tu empresa. En este orden la dejas funcionando: equipo, conexión, reglas y premios.",
    sections: [
      {
        title: "1. Revisa los datos de tu empresa",
        steps: ["Entra a «Equipo» y baja hasta «Empresa».", "Con «Editar», confirma la moneda y la zona horaria antes de empezar a sumar puntos."],
      },
      {
        title: "2. Invita a tu gente",
        steps: [
          "En «Equipo», toca «Agregar persona».",
          "Escribe su nombre y el mismo correo que usa en el CRM: así Racha sabe qué ventas son suyas.",
          "Elige el rol «Vendedor» o «Líder» y, si manejas sedes o zonas, su equipo.",
          "Copia el enlace que te damos y envíaselo por WhatsApp. La persona crea su contraseña y entra.",
        ],
        notes: ["El enlace vence en 7 días. Si se pierde, genera otro desde la misma lista.", "Si alguien se va, desactívalo: deja de entrar y sus puntos se conservan."],
      },
      {
        title: "3. Conecta tus ventas",
        intro: "En «Integraciones» hay dos caminos. Usa uno solo por negocio para que no sume dos veces.",
        steps: [
          "GoHighLevel, n8n, Zapier o Make: en «Conexión rápida», toca «Conectar» y sigue los pasos de la ventana.",
          "HubSpot o Pipedrive: en «CRM», pega el token.",
          "Haz una venta de prueba y mira la tarjeta: dice si entró bien o qué faltó.",
        ],
        notes: [
          "Kommo, Clientify, Zoho, Siigo, Alegra o Google Sheets pueden entrar por n8n, Zapier o Make si esa herramienta los conecta.",
          "Trata el enlace como una contraseña. Si alguien ajeno lo vio, usa «Cambiar enlace».",
        ],
      },
      {
        title: "4. Ajusta reglas y premios",
        steps: [
          "En «Reglas» decide cuánto vale cada actividad y cuántas veces al día suma.",
          "En «Juego y canjes» cambia los premios de ejemplo por los que de verdad puedes entregar.",
          "Cuéntale al equipo las reglas antes de empezar, y evita cambiarlas a mitad de semana.",
        ],
      },
      {
        title: "5. Comprueba que todo suma",
        steps: [
          "En «Integraciones», toca «Enviar evento de prueba».",
          "Elige una persona, «Negocio ganado» y un monto.",
          "Abre «Ranking»: los puntos deben aparecer. Es una actividad real: si no quieres dejarla, réstala con un ajuste en «Equipo».",
        ],
      },
    ],
  },
  {
    id: "lider",
    label: "Líder",
    lead: "Tu trabajo en Racha toma pocos minutos: mirar quién necesita ayuda, animar la semana y entregar los premios.",
    sections: [
      {
        title: "Cada día",
        steps: [
          "Abre «Resumen»: ves lo vendido, la actividad y quién lleva varios días hábiles sin moverse.",
          "Habla con esa persona. Es una señal para ayudar, no para regañar.",
          "Si en el resumen aparece actividad sin dueño, agrega a la persona con ese correo y sus puntos recientes se suman solos.",
        ],
      },
      {
        title: "Cada semana",
        steps: [
          "En «Juego y canjes», toca «Crear misión». Una sola meta clara funciona mejor que cinco.",
          "Elige si la cumple cada persona o el equipo completo.",
          "En «Canjes», entrega los premios pendientes. Si rechazas uno, las monedas vuelven a la persona.",
        ],
        notes: ["Un premio que no llega le quita el sentido al juego. Ofrece sólo lo que puedas entregar."],
      },
      {
        title: "La Arena en la TV",
        steps: ["En el computador conectado a la TV, abre «Arena para la TV».", "Toca «Pantalla completa». Cada negocio ganado se celebra con nombre y monto."],
        notes: ["Mientras la Arena está abierta, HubSpot y Pipedrive se actualizan cada minuto."],
      },
      {
        title: "Corregir puntos",
        steps: ["En «Equipo», abre el menú de la persona y elige «Ajustar puntos».", "Escribe el motivo: queda registrado."],
        notes: ["Si un negocio ganado se cae, Racha no resta los puntos solo. Hazlo aquí."],
      },
    ],
  },
  {
    id: "vendedor",
    label: "Vendedor",
    lead: "No tienes que llenar nada nuevo. Trabajas como siempre y aquí ves lo que ganas.",
    sections: [
      {
        title: "Entra por primera vez",
        steps: ["Abre el enlace que te envió tu líder.", "Crea tu contraseña y listo.", "Guarda la página en la pantalla de inicio del celular para tenerla a mano."],
      },
      {
        title: "Recibe tus puntos por Telegram",
        intro: "Es gratis y toma un minuto. Necesitas tener Telegram instalado.",
        steps: ["En «Inicio», toca «Conectar Telegram» y luego «Abrir Telegram».", "En el chat, toca «Iniciar».", "Te avisamos cuando ganas algo, y cada mañana te contamos cómo te fue ayer."],
        notes: ["En el chat, /puntos te dice cómo vas y /parar apaga los avisos.", "Si no ves la opción, tu empresa todavía no tiene los avisos activados."],
      },
      {
        title: "Cómo se gana",
        notes: [
          "Puntos: suben tu nivel y tu puesto en el ranking. No se gastan.",
          "Monedas: ganas una por cada punto y las cambias en «Premios».",
          "Racha: los días hábiles seguidos en que registras algo. El fin de semana no la rompe.",
          "Misiones: metas con fecha, tuyas o de tu equipo.",
          "Álbum: láminas que ganas al lograr metas grandes.",
        ],
      },
      {
        title: "Si no ves tus puntos",
        steps: [
          "Confirma que la venta esté ganada y a tu nombre en el CRM.",
          "Confirma con tu líder que tu correo en Racha sea el mismo del CRM.",
          "Si tu empresa usa HubSpot o Pipedrive, puede tardar hasta la siguiente sincronización.",
        ],
      },
    ],
  },
];

/** [qué, vendedor, líder, dirección] */
export const PERMISSIONS: [string, boolean, boolean, boolean][] = [
  ["Inicio, ranking, misiones, álbum, premios y Arena", true, true, true],
  ["Recibir avisos por Telegram", true, true, true],
  ["Ver el resumen de la empresa", false, true, true],
  ["Invitar personas y ajustar puntos", false, true, true],
  ["Cambiar reglas, misiones y premios, y entregar canjes", false, true, true],
  ["Conectar o desconectar CRM y enlaces", false, false, true],
  ["Cambiar los datos de la empresa y nombrar a otra Dirección", false, false, true],
];
