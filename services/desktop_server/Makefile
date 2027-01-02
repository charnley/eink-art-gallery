ROOT_DIR:=$(realpath $(shell dirname $(firstword $(MAKEFILE_LIST))))
GIT_ROOT:=$(shell git rev-parse --show-toplevel)

package=desktop_server
env=env
python=${env}/bin/python
hf_home:=$(or ${HF_HOME},${HOME}/.cache/huggingface)
refill_server=
push_server=
token=
image_model=
system_prompt=
refill_time=1 week

all: ${env}

## Env

${env}:
	uv venv ${env} --python 3.12
	uv pip install -r requirements.txt --python ./${env}/bin/python
	uv pip install -e . --python ./${env}/bin/python
	uv pip install -e ../shared/ --python ./${env}/bin/python
	uv pip install -e ../canvas_coordinator --python ./${env}/bin/python

login:
	@# https://huggingface.co/settings/tokens/new?tokenType=read
	${python} -c "from huggingface_hub import login; login()"

# Download Qwen4-35B-A3B GGUF + MTP draft head sequentially with rate limit
# (avoid parallel downloads via `llama download` / `llama serve -hf` which can saturate SSD)
download-qwen4:
	mkdir -p ${hf_home}/llama/UD-IQ4_XS ${hf_home}/llama/MTP
	B=https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF/resolve/main; \
	for f in \
		UD-IQ4_XS/Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf \
		UD-IQ4_XS/Qwen4-35B-A3B-UD-IQ4_XS-00002-of-00002.gguf \
		MTP/mtp-Qwen4-35B-A3B-Q4_K.gguf; do \
		until curl -L --fail -C - --limit-rate 20M --retry 5 -o "${hf_home}/llama/$$f" "$$B/$$f"; do sleep 10; done; \
		sync; sleep 5; \
	done

# Download krea/Krea-2-Turbo sequentially with rate limit (skips duplicate turbo.safetensors)
download-krea2:
	mkdir -p ${hf_home}/krea-2-turbo
	TOKEN=$$(cat ${hf_home}/token); \
	BASE=https://huggingface.co/krea/Krea-2-Turbo/resolve/main; \
	${python} -c 'from huggingface_hub import HfApi; [print(f) for f in HfApi().list_repo_files("krea/Krea-2-Turbo") if not f.startswith(".git") and f != "turbo.safetensors"]' | while IFS= read -r f; do \
		mkdir -p "${hf_home}/krea-2-turbo/$$(dirname "$$f")"; \
		until curl -sS -L --fail -C - --limit-rate 20M --retry 5 -H "Authorization: Bearer $$TOKEN" -o "${hf_home}/krea-2-turbo/$$f" "$$BASE/$$f"; do sleep 10; done; \
		sync; sleep 3; \
	done

## Python

start:
	make start-push push_server=${push_server}
	make start-refill refill_server=${refill_server}

refill-prompts:
	test ! -z "${refill_server}"
	test ! -z "${theme}"
	${python} -m ${package}.refill \
	--server-url ${refill_server} \
	prompts \
	--time "${refill_time}" \
	--theme "${theme}" \
	$(if ${system_prompt},--system-prompt ${system_prompt},) \
	--task-prompt ${GIT_ROOT}/assets/prompt_task.txt \
	$(if ${image_model},--image-model ${image_model},)

refill-images:
	test ! -z "${refill_server}"
	${python} -m ${package}.refill \
	--server-url ${refill_server} \
	images \
	$(if ${image_model},--image-model ${image_model},)

refill-all:
	test ! -z "${refill_server}"
	${python} -m ${package}.refill \
	--server-url ${refill_server} \
	all \
	--time "${refill_time}" \
	--theme "" \
	$(if ${system_prompt},--system-prompt ${system_prompt},) \
	--task-prompt ${GIT_ROOT}/assets/prompt_task.txt \
	$(if ${image_model},--image-model ${image_model},)

refill-all-theme:
	test ! -z "${refill_server}"
	test ! -z "${theme}"
	${python} -m ${package}.refill \
	--server-url ${refill_server} \
	all \
	--time "${refill_time}" \
	--theme "${theme}" \
	$(if ${system_prompt},--system-prompt ${system_prompt},) \
	--task-prompt ${GIT_ROOT}/assets/prompt_task_theme.txt \
	$(if ${image_model},--image-model ${image_model},)

start-api:
	test ! -z "${push_server}"
	test ! -z "${refill_server}"
	${python} -m ${package}.api --start --port 8080

fill-default-themes:
	@# WaveShare13BlackWhite960x680
	@# WaveShare13BlackRedWhite960x680
	@# WaveShare13FullColor1600x1200
	test ! -z "${refill_server}"
	${python} -m ${package}.themes \
	--canvas-server-url ${refill_server} \
	--prompts \
	"../../assets/prompts_sd3_color.txt SD3 WaveShare13FullColor1600x1200" \
	"../../assets/prompts_sd3_red.txt SD3 WaveShare13BlackRedWhite960x680" \
	"../../assets/prompts_sd3_bw.txt SD3 WaveShare13BlackWhite960x680"

## Development

start-jupyter:
	${python} -m jupyterlab
