/** Qué copiar y qué pasos seguir en cada herramienta sin código. */
import type { InboundHook } from "@/lib/api";

export type HookProvider = InboundHook["provider"];

/** Datos que se envían. La clave es el nombre exacto que entiende el servidor. */
export const FIELDS: [name: string, meaning: string][] = [
  ["vendedor", "correo del vendedor, el mismo que tiene en Racha"],
  ["id", "id del negocio o de la actividad en tu sistema; evita que sume dos veces"],
  ["titulo", "nombre del negocio (opcional)"],
  ["monto", "valor de la venta (opcional)"],
];

const SAMPLE = { vendedor: "laura@tuempresa.com", id: "1042", titulo: "Contrato Alpina", monto: 12500000 };
export const sampleBody = () => JSON.stringify(SAMPLE);

/** Nodo de n8n listo para pegar en el lienzo con Ctrl+V. */
export function n8nNode(url: string): string {
  return JSON.stringify({
    nodes: [
      {
        parameters: {
          method: "POST",
          url,
          sendBody: true,
          specifyBody: "json",
          jsonBody:
            "={{ JSON.stringify({ vendedor: $json.vendedor, id: $json.id, titulo: $json.titulo, monto: $json.monto }) }}",
          options: {},
        },
        id: "racha-enviar",
        name: "Enviar a Racha",
        type: "n8n-nodes-base.httpRequest",
        typeVersion: 4.2,
        position: [0, 0],
      },
    ],
    connections: {},
  });
}

export const TOOLS: Record<HookProvider, { name: string; summary: string; steps: string[]; note?: string }> = {
  gohighlevel: {
    name: "GoHighLevel",
    summary: "Pega el enlace en un flujo de trabajo. Racha ya entiende los datos que envía.",
    steps: [
      "En Automation → Workflows crea un flujo. Para ventas, usa el disparador de cambio de estado de la oportunidad y filtra por «Won».",
      "Agrega la acción Webhook, método POST, y pega el enlace.",
      "En Custom Data agrega la clave «vendedor» con el correo del usuario asignado, elegido de la lista de campos.",
      "Publica el flujo y gana una oportunidad de prueba que tenga un responsable asignado.",
    ],
    note: "Crea un flujo por cada tipo de actividad, cada uno con su enlace.",
  },
  n8n: {
    name: "n8n",
    summary: "Copia el nodo ya armado y pégalo en tu flujo.",
    steps: [
      "Copia el nodo y pégalo en el lienzo de n8n con Ctrl+V (Cmd+V en Mac).",
      "Conéctalo después del nodo que trae la venta o la actividad.",
      "En el cuerpo, cambia cada $json.… por el campo que corresponde en tus datos.",
      "Ejecuta el flujo con un dato real.",
    ],
  },
  zapier: {
    name: "Zapier",
    summary: "Une a Racha con las aplicaciones que ya conectas en Zapier.",
    steps: [
      "Crea un Zap con el disparador de tu programa, por ejemplo una fila nueva en Google Sheets.",
      "Como acción elige Webhooks by Zapier → POST y pega el enlace en URL.",
      "En Payload Type elige json y en Data agrega los campos de abajo.",
      "Prueba el paso y publica el Zap.",
    ],
    note: "Webhooks by Zapier necesita un plan de pago de Zapier. Make y n8n son alternativas.",
  },
  make: {
    name: "Make",
    summary: "Un módulo HTTP al final de tu escenario.",
    steps: [
      "Después del módulo que trae la venta, agrega HTTP → Make a request.",
      "Pega el enlace en URL, método POST, cuerpo de tipo JSON (application/json).",
      "Pega el ejemplo en el contenido y cambia cada valor por el campo de tu escenario.",
      "Ejecuta una vez con un dato real y activa el escenario.",
    ],
  },
  webhook: {
    name: "Otra herramienta",
    summary: "Para cualquier programa que pueda llamar una dirección web.",
    steps: [
      "Busca en tu programa la opción «webhook» o «llamar a una URL».",
      "Pega el enlace, con método POST y formato JSON.",
      "Envía los campos de abajo con esos mismos nombres.",
    ],
  },
};
