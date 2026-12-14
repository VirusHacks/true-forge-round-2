# Stock TrueForge 0.189.0 in standalone mode (SQLite in /data).
FROM node:22-slim
RUN npm install -g @truefoundry/trueforge@0.189.0
ENV HOST=0.0.0.0 PORT=8790 HOME=/data
VOLUME /data
EXPOSE 8790
CMD ["trueforge"]
