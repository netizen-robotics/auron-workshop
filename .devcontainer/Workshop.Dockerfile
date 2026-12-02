FROM public.ecr.aws/netizen-robotics/auron-workshop@sha256:8b061824715d0341456d2ec3eb57bc2ece107f6f41e92a82022f865c7b6afb3e

COPY requirements.txt /tmp/auron-workshop-requirements.txt
RUN /opt/auron-venv/bin/python -m pip install --no-cache-dir -r /tmp/auron-workshop-requirements.txt \
    && rm /tmp/auron-workshop-requirements.txt
