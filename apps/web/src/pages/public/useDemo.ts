import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useSession } from "@/lib/session";

/** Abre la demo desde cualquier pantalla pública. */
export function useDemo() {
  const { startDemo } = useSession();
  const navigate = useNavigate();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const start = async () => {
    setPending(true);
    setError("");
    try {
      await startDemo();
      navigate("/app");
    } catch (cause) {
      setError((cause as Error).message);
      setPending(false);
    }
  };
  return { start, pending, error };
}
