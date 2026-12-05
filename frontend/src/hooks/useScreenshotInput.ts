import { useEffect, useEffectEvent, useState } from "react";

const MAX_BYTES = 10 * 1024 * 1024;
const IMAGE_TYPES = ["image/png", "image/jpeg"];

/** The screenshot the player chose: from the file picker, a drop, Ctrl+V, or a Live Scout frame.
 * While `listening` is on, a pasted image or a file dropped anywhere on the page is used (not opened by the browser).
 * Problems are reported through `onError` (null clears it). */
export function useScreenshotInput(listening: boolean, onError: (message: string | null) => void) {
  const [file, setFile] = useState<File | null>(null);
  const [imageUrl, setImageUrl] = useState<string | null>(null);

  useEffect(
    () => () => {
      if (imageUrl) URL.revokeObjectURL(imageUrl);
    },
    [imageUrl],
  );

  const take = (f: File) => {
    setFile(f);
    setImageUrl(URL.createObjectURL(f));
  };

  const pickFile = (f: File | undefined) => {
    if (!f) return;
    if (!IMAGE_TYPES.includes(f.type)) return onError("Please choose a PNG or JPEG screenshot.");
    if (f.size > MAX_BYTES)
      return onError("That image is over 10 MB. Please use a smaller screenshot.");
    onError(null);
    take(f);
  };

  const onPageFile = useEffectEvent((f: File | undefined) => pickFile(f));
  useEffect(() => {
    if (!listening) return;
    const onPaste = (e: ClipboardEvent) => {
      const image = Array.from(e.clipboardData?.files ?? []).find((f) =>
        f.type.startsWith("image/"),
      );
      if (!image) return;
      e.preventDefault();
      onPageFile(image);
    };
    const onDragOver = (e: DragEvent) => e.preventDefault();
    const onDrop = (e: DragEvent) => {
      e.preventDefault();
      onPageFile(e.dataTransfer?.files[0]);
    };
    window.addEventListener("paste", onPaste);
    window.addEventListener("dragover", onDragOver);
    window.addEventListener("drop", onDrop);
    return () => {
      window.removeEventListener("paste", onPaste);
      window.removeEventListener("dragover", onDragOver);
      window.removeEventListener("drop", onDrop);
    };
  }, [listening]);

  const clear = () => {
    setFile(null);
    setImageUrl(null);
  };

  return { file, imageUrl, pickFile, takeFrame: take, clear };
}
