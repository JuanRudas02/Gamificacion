/**
 * Los diálogos se abren sin un `Trigger` de Radix, que por eso no sabe a dónde devolver el foco y lo
 * pierde al cerrar. Se recuerda lo último enfocado fuera de cualquier capa y se vuelve ahí.
 */
const LAYERS = "[role=dialog],[role=alertdialog],[role=menu],[role=listbox]";
let last: HTMLElement | null = null;

document.addEventListener("focusin", ({ target }) => {
  if (target instanceof HTMLElement && !target.closest(LAYERS)) last = target;
});

export function returnFocus(event: Event) {
  if (event.defaultPrevented) return;
  event.preventDefault();
  // Si un diálogo dio paso a otro, el foco es del nuevo.
  if (!document.querySelector("[role=dialog],[role=alertdialog]") && last?.isConnected) last.focus();
}
