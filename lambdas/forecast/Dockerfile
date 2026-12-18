# Build context is the repository root (see infra/template.yaml, DockerContext).
FROM public.ecr.aws/lambda/python:3.12

RUN dnf install -y libgomp && dnf clean all
RUN pip install --no-cache-dir numpy==2.2.6 lightgbm==4.7.0

COPY src/aagahi/__init__.py src/aagahi/config.py ${LAMBDA_TASK_ROOT}/aagahi/
COPY src/aagahi/model/__init__.py src/aagahi/model/serve.py ${LAMBDA_TASK_ROOT}/aagahi/model/
COPY src/aagahi/live/ ${LAMBDA_TASK_ROOT}/aagahi/live/
COPY data/artifacts/model/ ${LAMBDA_TASK_ROOT}/artifacts/model/
COPY data/artifacts/evidence_labels.json ${LAMBDA_TASK_ROOT}/artifacts/evidence_labels.json
COPY data/advisories/templates_en.json data/advisories/templates_hi.json data/advisories/templates_gu.json ${LAMBDA_TASK_ROOT}/artifacts/advisories/
COPY lambdas/forecast/app.py ${LAMBDA_TASK_ROOT}/app.py

ENV AAGAHI_ARTIFACTS=${LAMBDA_TASK_ROOT}/artifacts
# The build fails if the model does not reproduce reference.json here.
RUN python -m aagahi.live.verify

CMD ["app.handler"]
