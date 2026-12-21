const ALLOWED_IMAGE_TYPES = new Set(["image/jpeg", "image/png", "image/webp"]);
const DEFAULT_MAX_DIMENSION = 1600;
const DEFAULT_QUALITY = 0.82;
export const MAX_RECEIPT_FILE_BYTES = 5 * 1024 * 1024;
export const MAX_RAW_RECEIPT_FILE_BYTES = 25 * 1024 * 1024;

export interface ResizedDimensions {
  width: number;
  height: number;
  resized: boolean;
}

/**
 * Computes aspect-preserving target dimensions capped at maxDim on the longest side.
 */
export function computeResizedDimensions(
  width: number,
  height: number,
  maxDim = DEFAULT_MAX_DIMENSION,
): ResizedDimensions {
  const safeW = Math.max(1, Math.round(width));
  const safeH = Math.max(1, Math.round(height));
  const cap = Math.max(1, Math.round(maxDim));
  const longest = Math.max(safeW, safeH);
  if (longest <= cap) {
    return { width: safeW, height: safeH, resized: false };
  }
  const scale = cap / longest;
  return {
    width: Math.max(1, Math.round(safeW * scale)),
    height: Math.max(1, Math.round(safeH * scale)),
    resized: true,
  };
}

export function isAllowedReceiptImageType(mimeType: string): boolean {
  return ALLOWED_IMAGE_TYPES.has((mimeType || "").trim().toLowerCase());
}

function toJpgFileName(originalName: string): string {
  const trimmed = (originalName || "receipt").trim();
  const base = trimmed.replace(/\.[^.]+$/, "") || "receipt";
  return `${base}.jpg`;
}

/**
 * Client-side canvas compression for payment receipt screenshots.
 * Compresses oversized images (up to MAX_RAW_RECEIPT_FILE_BYTES) before enforcing
 * MAX_RECEIPT_FILE_BYTES on the resulting file, and safely falls back to the
 * original file when within limits if canvas/bitmap APIs are unavailable.
 */
export async function compressReceiptImage(
  file: File,
  options?: { maxDimension?: number; quality?: number },
): Promise<File> {
  if (!isAllowedReceiptImageType(file.type)) {
    throw new Error("unsupported_image_type");
  }
  if (file.size > MAX_RAW_RECEIPT_FILE_BYTES) {
    throw new Error("file_too_large");
  }
  if (
    typeof document === "undefined" ||
    typeof createImageBitmap !== "function"
  ) {
    if (file.size > MAX_RECEIPT_FILE_BYTES) {
      throw new Error("file_too_large");
    }
    return file;
  }

  const maxDimension = options?.maxDimension ?? DEFAULT_MAX_DIMENSION;
  const quality = options?.quality ?? DEFAULT_QUALITY;

  let bitmap: ImageBitmap | null = null;
  try {
    bitmap = await createImageBitmap(file);
    const { width, height } = computeResizedDimensions(
      bitmap.width,
      bitmap.height,
      maxDimension,
    );

    const canvas = document.createElement("canvas");
    canvas.width = width;
    canvas.height = height;
    const ctx = canvas.getContext("2d");
    if (!ctx) {
      if (file.size > MAX_RECEIPT_FILE_BYTES) {
        throw new Error("file_too_large");
      }
      return file;
    }

    // Fill white background so transparent PNG/WEBP screenshots flatten cleanly to JPEG.
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(0, 0, width, height);
    ctx.drawImage(bitmap, 0, 0, width, height);

    const qualitySteps = [quality, 0.7, 0.55].filter(
      (q, idx, arr) => q <= quality && arr.indexOf(q) === idx,
    );
    let blob: Blob | null = null;
    for (const q of qualitySteps) {
      const candidate = await new Promise<Blob | null>((resolve) => {
        canvas.toBlob((result) => resolve(result), "image/jpeg", q);
      });
      if (!candidate || candidate.size === 0) {
        continue;
      }
      blob = candidate;
      if (candidate.size <= MAX_RECEIPT_FILE_BYTES) {
        break;
      }
    }

    if (!blob || blob.size === 0) {
      if (file.size > MAX_RECEIPT_FILE_BYTES) {
        throw new Error("file_too_large");
      }
      return file;
    }

    if (blob.size < file.size || file.size > MAX_RECEIPT_FILE_BYTES) {
      if (blob.size > MAX_RECEIPT_FILE_BYTES) {
        throw new Error("file_too_large");
      }
      return new File([blob], toJpgFileName(file.name), {
        type: "image/jpeg",
        lastModified: Date.now(),
      });
    }

    if (file.size > MAX_RECEIPT_FILE_BYTES) {
      throw new Error("file_too_large");
    }
    return file;
  } catch (err) {
    if (err instanceof Error && err.message === "file_too_large") {
      throw err;
    }
    if (file.size > MAX_RECEIPT_FILE_BYTES) {
      throw new Error("file_too_large");
    }
    return file;
  } finally {
    bitmap?.close();
  }
}
