# Plantilla del overlay EKS. NO editar kustomization.yaml a mano:
# lo genera deploy/aws/04-deploy.sh desde deploy/aws/config.env.
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization

namespace: llm

resources:
  - ../prod

components:
  - ../../components/argo-rollouts

images:
  - name: ghcr.io/your-org/llm-gateway
    newName: __REG__/llm-gateway
    newTag: "__VERSION__"
  - name: ghcr.io/your-org/llm-inference
    newName: __REG__/llm-inference
    newTag: "__INFERENCE_TAG__"

configMapGenerator:
  - name: llm-gateway-config
    behavior: merge
    literals:
      - LLM_GPU_ENABLED=__GPU_ENABLED__
      - LLM_PUBLIC_API_URL=https://__DOMAIN__

patches:
  - target: { kind: Ingress, name: llm-gateway }
    patch: |-
      - op: replace
        path: /spec/rules/0/host
        value: __DOMAIN__
      - op: replace
        path: /spec/tls/0/hosts/0
        value: __DOMAIN__
  - target: { kind: HorizontalPodAutoscaler, name: llm-inference }
    patch: |-
      - op: replace
        path: /spec/maxReplicas
        value: __GPU_MAX__
