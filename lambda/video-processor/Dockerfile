# Etapa 1: descarga FFmpeg estático (Amazon Linux 2023 no trae el paquete `ffmpeg` en sus repositorios).
# La URL «release» de johnvansickle.com es móvil: si publican otra versión, el SHA-256 falla y el build se detiene
# (es lo buscado). Para actualizar, descargar los dos archivos, verificar el .md5 que publica el sitio y cambiar los SHA.
FROM public.ecr.aws/lambda/nodejs:24 AS ffmpeg
ARG FFMPEG_SHA256_AMD64=abda8d77ce8309141f83ab8edf0596834087c52467f6badf376a6a2a4c87cf67
ARG FFMPEG_SHA256_ARM64=f4149bb2b0784e30e99bdda85471c9b5930d3402014e934a5098b41d0f7201b1
RUN dnf install -y tar xz && dnf clean all
RUN set -eu; \
    case "$(uname -m)" in \
      x86_64)  ARCH=amd64; SHA="$FFMPEG_SHA256_AMD64" ;; \
      aarch64) ARCH=arm64; SHA="$FFMPEG_SHA256_ARM64" ;; \
      *) echo "arquitectura no soportada: $(uname -m)" >&2; exit 1 ;; \
    esac; \
    curl -fsSL -o /tmp/ffmpeg.tar.xz "https://johnvansickle.com/ffmpeg/releases/ffmpeg-release-${ARCH}-static.tar.xz"; \
    echo "${SHA}  /tmp/ffmpeg.tar.xz" | sha256sum -c -; \
    mkdir /tmp/ff && tar -xJf /tmp/ffmpeg.tar.xz -C /tmp/ff --strip-components=1; \
    install -m 0755 /tmp/ff/ffmpeg /usr/local/bin/ffmpeg

# Etapa 2: imagen final, sin herramientas de compilación ni descarga
FROM public.ecr.aws/lambda/nodejs:24
COPY --from=ffmpeg /usr/local/bin/ffmpeg /usr/local/bin/ffmpeg

COPY package.json package-lock.json ./
RUN npm ci --omit=dev

COPY index.js ./

# Sin privilegios de root (UID numérico: Lambda exige que el usuario pueda leer los archivos, que son legibles por todos)
USER 1000

CMD ["index.handler"]
