import { ChevronLeft, ChevronRight, Download, X } from "lucide-react";
import { useEffect } from "react";

import { Button } from "@/components/ui/button";

interface LightboxImage {
  url: string;
  name: string;
}

interface ImageLightboxProps {
  images: LightboxImage[];
  index: number;
  open: boolean;
  onClose: () => void;
  onChangeIndex: (next: number) => void;
}

export function ImageLightbox({ images, index, open, onClose, onChangeIndex }: ImageLightboxProps) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
      if (e.key === "ArrowLeft" && images.length > 1) {
        onChangeIndex((index - 1 + images.length) % images.length);
      }
      if (e.key === "ArrowRight" && images.length > 1) {
        onChangeIndex((index + 1) % images.length);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, index, images.length, onClose, onChangeIndex]);

  if (!open || images.length === 0) return null;
  const current = images[Math.min(index, images.length - 1)];

  return (
    <div
      className="fixed inset-0 z-50 bg-black/90 flex flex-col"
      role="dialog"
      aria-modal="true"
      aria-label="图片预览"
    >
      <div className="flex items-center justify-between px-4 py-3 text-white">
        <div className="text-sm truncate max-w-[65%]">
          {current.name} ({index + 1} / {images.length})
        </div>
        <div className="flex items-center gap-2">
          <Button variant="ghost" size="icon" className="text-white hover:bg-white/15" asChild>
            <a href={current.url} download={current.name} aria-label="下载图片">
              <Download className="size-4" />
            </a>
          </Button>
          <Button
            variant="ghost"
            size="icon"
            className="text-white hover:bg-white/15"
            onClick={onClose}
            aria-label="关闭预览"
          >
            <X className="size-5" />
          </Button>
        </div>
      </div>

      <div className="flex-1 flex items-center justify-center relative px-4 pb-6 overflow-hidden">
        {images.length > 1 && (
          <Button
            variant="ghost"
            size="icon"
            className="absolute left-3 text-white hover:bg-white/15 size-10"
            onClick={() => onChangeIndex((index - 1 + images.length) % images.length)}
            aria-label="上一张"
          >
            <ChevronLeft className="size-6" />
          </Button>
        )}
        <img
          src={current.url}
          alt={current.name}
          className="max-h-full max-w-full object-contain rounded"
        />
        {images.length > 1 && (
          <Button
            variant="ghost"
            size="icon"
            className="absolute right-3 text-white hover:bg-white/15 size-10"
            onClick={() => onChangeIndex((index + 1) % images.length)}
            aria-label="下一张"
          >
            <ChevronRight className="size-6" />
          </Button>
        )}
      </div>
    </div>
  );
}
