import { useRef } from "react";
// A retry of the same submission keeps its UUID even when the response was lost.
export function useSubmission() {
  const ref = useRef({ key: "", id: "" });
  return (input: object) => {
    const key = JSON.stringify(input);
    if (ref.current.key !== key) ref.current = { key, id: crypto.randomUUID() };
    return { ...input, id: ref.current.id };
  };
}
