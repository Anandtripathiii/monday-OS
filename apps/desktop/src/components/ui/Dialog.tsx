import { useEffect, useRef, type ReactNode } from "react";
import { X } from "lucide-react";

interface Props {
  title: string;
  children: ReactNode;
  onClose: () => void;
}

export function Dialog({ title, children, onClose }: Props) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    dialog.showModal();
    return () => dialog.close();
  }, []);

  return (
    <dialog ref={ref} className="workspace-dialog" aria-label={title} onCancel={(event) => {
      event.preventDefault();
      onClose();
    }}>
      <header className="dialog-header">
        <h2>{title}</h2>
        <button className="win-ctrl-btn close" aria-label={`Close ${title}`} onClick={onClose}><X size={17} /></button>
      </header>
      <div className="dialog-body">{children}</div>
    </dialog>
  );
}
