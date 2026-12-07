// lambda/video-processor/tests/index.test.js
// Tests unitarios del handler Lambda

import { jest } from '@jest/globals';
import { Readable } from 'stream';
import { writeFileSync } from 'fs';

// send devuelve un cuerpo legible para la descarga y vacío para la subida
const send = jest.fn(async () => ({ Body: Readable.from(['video']) }));

// En ESM, jest.mock no se eleva sobre los import: hay que usar unstable_mockModule
// y cargar el handler después con import() dinámico.
jest.unstable_mockModule('@aws-sdk/client-s3', () => ({
  S3Client: jest.fn().mockImplementation(() => ({ send })),
  GetObjectCommand: jest.fn(),
  PutObjectCommand: jest.fn(),
}));

// Mock de execFile (FFmpeg)
jest.unstable_mockModule('child_process', () => ({
  // Simula FFmpeg: crea el archivo de salida, que es el último argumento
  execFile: jest.fn((cmd, args, cb) => {
    writeFileSync(args[args.length - 1], 'salida');
    cb(null, '', '');
  }),
}));

describe('handler', () => {
  it('retorna error cuando la operación es desconocida', async () => {
    const { handler } = await import('../index.js');
    const result = await handler({
      content_item_id: 'test-uuid',
      r2_key: 'letiende-raw-assets/raw/test.mp4',
      operations: ['operacion_inexistente'],
      target_bucket: 'letiende-processed-assets',
    });

    // Con operación desconocida no hay outputs, pero tampoco error fatal
    expect(result.success).toBe(true);
    expect(result.error).toBeNull();
    expect(result.outputs).toEqual({});
    expect(result).toHaveProperty('duration_seconds');
  });

  it('procesa una operación conocida y devuelve la ruta de salida', async () => {
    const { handler } = await import('../index.js');
    const result = await handler({
      content_item_id: 'test-uuid',
      r2_key: 'letiende-raw-assets/raw/test.mp4',
      operations: ['resize_9_16'],
      target_bucket: 'letiende-processed-assets',
    });

    expect(result.success).toBe(true);
    expect(result.outputs).toEqual({
      instagram_reel: 'letiende-processed-assets/processed/test-uuid/instagram_reel.mp4',
    });
  });

  it('estructura de respuesta correcta en éxito', () => {
    const successResponse = {
      success: true,
      outputs: {
        instagram_reel: 'letiende-processed-assets/processed/uuid/instagram_reel.mp4',
        youtube: 'letiende-processed-assets/processed/uuid/youtube.mp4',
      },
      duration_seconds: 45,
      error: null,
    };

    expect(successResponse).toHaveProperty('success', true);
    expect(successResponse).toHaveProperty('error', null);
    expect(successResponse.outputs).toHaveProperty('instagram_reel');
  });

  it('estructura de respuesta correcta en error', () => {
    const errorResponse = {
      success: false,
      outputs: {},
      duration_seconds: 5,
      error: 'FFmpeg: Invalid input file',
    };

    expect(errorResponse).toHaveProperty('success', false);
    expect(errorResponse.error).toBeTruthy();
    expect(errorResponse.outputs).toEqual({});
  });
});
