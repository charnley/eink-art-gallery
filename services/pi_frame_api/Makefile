ROOT_DIR:=$(shell dirname $(realpath $(firstword $(MAKEFILE_LIST))))

conda=conda
python=./env/bin/python
pip=pip
package=eink_rpi_api

port=8080
rpi_hostname=

epd_type=BlackRed13

.PHONY: build check clean test

# setup

all: epaper.git env dev-pip

env:
	python3 -m venv ./$@ --system-site-packages
	./$@/bin/python -m pip install --only-binary=:all: -r ./requirements.txt
	make dev-pip python=./$@/bin/python

dev-pip: epaper.git
	${python} -m pip install -e .
	${python} -m pip install -e ../shared/

.PHONY: epaper.git

epaper.git:
	@# NOTE Check if this links the EPD you need
	git clone https://github.com/waveshareteam/e-Paper.git $@ --depth 1 --quiet
	ln -s ${ROOT_DIR}/$@/RaspberryPi_JetsonNano/python/lib/waveshare_epd ./src/waveshare_epd
	ln -s ${ROOT_DIR}/$@/E-paper_Separate_Program/13.3inch_e-Paper_E/RaspberryPi/python/lib/ ./src/waveshare_epd_13in3e

fonts:
	mkdir -p ${HOME}/.fonts/
	mkdir $@
	cd $@ && wget -O fira.zip https://github.com/mozilla/Fira/archive/master.zip
	cd $@ && unzip fira.zip
	cp $@/Fira-master/ttf/*.ttf ${HOME}/.fonts/
	rm -r $@
	rm -rf ~/.cache/matplotlib/

# start

dev:
	${python} -m ${package} --start --port ${port} --reload --logging-config ./logging_config.yaml

start:
	${python} -m ${package} --start --port ${port} --logging-config ./logging_config.yaml

# system service

service_name=eink-frame-api
service_user=$(shell id -un)

build-service:
	test -d ${ROOT_DIR}/env
	test -x ${ROOT_DIR}/${python}
	SERVICE_USER=${service_user} ROOT_DIR=${ROOT_DIR} PORT=${port} envsubst '$${SERVICE_USER} $${ROOT_DIR} $${PORT}' < ${ROOT_DIR}/systemd/${service_name}.service.in > ${ROOT_DIR}/systemd/${service_name}.service

install-service:
	sudo cp ${ROOT_DIR}/systemd/${service_name}.service /etc/systemd/system/${service_name}.service
	sudo systemctl daemon-reload
	sudo systemctl enable --now ${service_name}
	systemctl status ${service_name} --no-pager

uninstall-service:
	sudo systemctl disable --now ${service_name}
	sudo rm /etc/systemd/system/${service_name}.service
	sudo systemctl daemon-reload

log-service:
	journalctl -u ${service_name} -f

log-service-live:
	journalctl -u ${service_name} -f

log-service-error:
	journalctl -u ${service_name} -p err

log-service-boot-1:
	journalctl -u ${service_name} -b -1

# development

test:
	${python} -m pytest ./tests/

todo:
	grep "# TODO" */*.py | sed -e 's/    //g' | sed -e 's/# TODO//'

# clean

clean:
	rm -r build *.pyc __pycache__ _tmp_* *.egg-info
