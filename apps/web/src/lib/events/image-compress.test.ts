import assert from "node:assert/strict";
import test from "node:test";

import {
  compressReceiptImage,
  computeResizedDimensions,
  isAllowedReceiptImageType,
  MAX_RAW_RECEIPT_FILE_BYTES,
  MAX_RECEIPT_FILE_BYTES,
} from "./image-compress.ts";

test("computeResizedDimensions leaves small images unchanged", () => {
  assert.deepEqual(computeResizedDimensions(800, 600, 1600), {
    width: 800,
    height: 600,
    resized: false,
  });
  assert.deepEqual(computeResizedDimensions(1600, 1200, 1600), {
    width: 1600,
    height: 1200,
    resized: false,
  });
});

test("computeResizedDimensions caps longest side while preserving aspect ratio", () => {
  assert.deepEqual(computeResizedDimensions(3200, 1600, 1600), {
    width: 1600,
    height: 800,
    resized: true,
  });
  assert.deepEqual(computeResizedDimensions(1200, 2400, 1600), {
    width: 800,
    height: 1600,
    resized: true,
  });
  assert.deepEqual(computeResizedDimensions(4000, 100, 1000), {
    width: 1000,
    height: 25,
    resized: true,
  });
});

test("computeResizedDimensions protects against zero or negative dimensions", () => {
  assert.deepEqual(computeResizedDimensions(0, -10, 1600), {
    width: 1,
    height: 1,
    resized: false,
  });
});

test("isAllowedReceiptImageType accepts JPEG, PNG, and WEBP only", () => {
  assert.equal(isAllowedReceiptImageType("image/jpeg"), true);
  assert.equal(isAllowedReceiptImageType("IMAGE/PNG"), true);
  assert.equal(isAllowedReceiptImageType("image/webp"), true);
  assert.equal(isAllowedReceiptImageType("image/gif"), false);
  assert.equal(isAllowedReceiptImageType("application/pdf"), false);
  assert.equal(isAllowedReceiptImageType(""), false);
});

test("compressReceiptImage validates type and size and falls back safely in Node", async () => {
  const badFile = new File(["hello"], "doc.pdf", { type: "application/pdf" });
  await assert.rejects(
    () => compressReceiptImage(badFile),
    /unsupported_image_type/,
  );

  const bigBuffer = new Uint8Array(MAX_RECEIPT_FILE_BYTES + 1);
  const bigFile = new File([bigBuffer], "huge.jpg", { type: "image/jpeg" });
  await assert.rejects(() => compressReceiptImage(bigFile), /file_too_large/);

  const validFile = new File([new Uint8Array([255, 216, 255])], "shot.jpg", {
    type: "image/jpeg",
  });
  const result = await compressReceiptImage(validFile);
  assert.equal(result, validFile);
});

test("compressReceiptImage compresses oversized raw images before enforcing 5 MB limit", async () => {
  const originalDocument = globalThis.document;
  const originalCreateImageBitmap = globalThis.createImageBitmap;

  let bitmapCalls = 0;
  let nextBlobSize = 350_000;

  const mockCanvas = {
    width: 0,
    height: 0,
    getContext() {
      return {
        fillStyle: "",
        fillRect() {},
        drawImage() {},
      };
    },
    toBlob(cb: (blob: Blob | null) => void) {
      cb(new Blob([new Uint8Array(nextBlobSize)], { type: "image/jpeg" }));
    },
  };

  Object.defineProperty(globalThis, "document", {
    configurable: true,
    value: {
      createElement(tag: string) {
        assert.equal(tag, "canvas");
        return mockCanvas;
      },
    },
  });
  Object.defineProperty(globalThis, "createImageBitmap", {
    configurable: true,
    value: async () => {
      bitmapCalls += 1;
      return {
        width: 3200,
        height: 2400,
        close() {},
      };
    },
  });

  try {
    // Above 25 MB raw browser safety cap -> rejected before decoding
    const overRawCap = new File(
      [new Uint8Array(MAX_RAW_RECEIPT_FILE_BYTES + 1)],
      "raw-camera.png",
      { type: "image/png" },
    );
    await assert.rejects(
      () => compressReceiptImage(overRawCap),
      /file_too_large/,
    );
    assert.equal(bitmapCalls, 0);

    // 7 MB raw screenshot -> compressed to ~350 KB JPEG -> succeeds
    const largeRaw = new File(
      [new Uint8Array(7 * 1024 * 1024)],
      "phone-shot.png",
      { type: "image/png" },
    );
    nextBlobSize = 350_000;
    const compressed = await compressReceiptImage(largeRaw);
    assert.equal(bitmapCalls, 1);
    assert.equal(compressed.type, "image/jpeg");
    assert.equal(compressed.name, "phone-shot.jpg");
    assert.equal(compressed.size, 350_000);
    assert.equal(mockCanvas.width, 1600);
    assert.equal(mockCanvas.height, 1200);

    // 7 MB raw screenshot whose compressed output still exceeds 5 MB -> rejected
    nextBlobSize = MAX_RECEIPT_FILE_BYTES + 1024;
    await assert.rejects(
      () => compressReceiptImage(largeRaw),
      /file_too_large/,
    );
  } finally {
    if (originalDocument === undefined) {
      Reflect.deleteProperty(globalThis, "document");
    } else {
      Object.defineProperty(globalThis, "document", {
        configurable: true,
        value: originalDocument,
      });
    }
    if (originalCreateImageBitmap === undefined) {
      Reflect.deleteProperty(globalThis, "createImageBitmap");
    } else {
      Object.defineProperty(globalThis, "createImageBitmap", {
        configurable: true,
        value: originalCreateImageBitmap,
      });
    }
  }
});
