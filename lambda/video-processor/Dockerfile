FROM public.ecr.aws/lambda/nodejs:20

# Instalar FFmpeg
RUN dnf install -y ffmpeg && dnf clean all

COPY package.json package-lock.json ./
RUN npm ci --omit=dev

COPY index.js ./

# Sin privilegios de root (UID numérico: Lambda exige que el usuario pueda leer los archivos, que son legibles por todos)
USER 1000

CMD ["index.handler"]
