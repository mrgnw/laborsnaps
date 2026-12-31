# /// script
# requires-python = ">=3.14"
# dependencies = ["numpy", "pillow"]
# ///
# with-server --max-seconds 900 --server 'env LSN_PORT={port} LSN_DATA={tmp} uv run server/main.py' \
# 	-- uv run analysis/e2e_app.py {url}
import asyncio
import json
import os
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

import numpy as np
from PIL import Image

APP = Path(__file__).parent.parent / 'app'
BUNDLE_ID = 'es.xcc.laborsnaps'
BYTES_PER_SECOND = 2_000_000
BACKGROUND, FOREGROUND = 0, 1
RUNS = [
	('switch', BACKGROUND, True),
	('terminate', BACKGROUND, True),
	('terminate', FOREGROUND, False),
]


def run(*command, **options):
	return subprocess.run(command, check=True, capture_output=True, text=True, **options).stdout


def booted_simulator():
	listing = json.loads(run('xcrun', 'simctl', 'list', 'devices', 'booted', '-j'))
	booted = [device['udid'] for devices in listing['devices'].values() for device in devices]
	assert len(booted) == 1, f'boot exactly one simulator, found {len(booted)}'
	return booted[0]


async def throttle(reader, writer, bytes_per_second):
	while chunk := await reader.read(65536):
		writer.write(chunk)
		await writer.drain()
		if bytes_per_second:
			await asyncio.sleep(len(chunk) / bytes_per_second)
	writer.close()


def start_slow_proxy(upstream):
	ready = threading.Event()
	address = {}

	async def handle(client_reader, client_writer):
		server_reader, server_writer = await asyncio.open_connection(upstream.hostname, upstream.port)
		await asyncio.gather(
			throttle(client_reader, server_writer, BYTES_PER_SECOND),
			throttle(server_reader, client_writer, None),
			return_exceptions=True,
		)

	async def serve():
		server = await asyncio.start_server(handle, '127.0.0.1', 0, limit=65536)
		address['port'] = server.sockets[0].getsockname()[1]
		ready.set()
		await server.serve_forever()

	threading.Thread(target=asyncio.run, args=(serve(),), daemon=True).start()
	assert ready.wait(10), 'proxy did not start'
	return f'http://127.0.0.1:{address["port"]}'


def probe_source(source):
	replacements = [
		('uploadAsync,\n', 'uploadAsync,\n\t\tdocumentDirectory,\n\t\treadAsStringAsync,\n'),
		('${SERVER_URL}', '${probeUrl}'),
		('sessionType: FileSystemSessionType.BACKGROUND', 'sessionType: probeSession'),
		(
			"let status = $state('Ready');",
			(
				"let status = $state('Ready');\n"
				'\tlet probeUrl = SERVER_URL;\n'
				'\tlet probeSession = FileSystemSessionType.BACKGROUND;\n'
				'\treadAsStringAsync(`${documentDirectory}probe.json`).then(text => {\n'
				'\t\tconst probe = JSON.parse(text);\n'
				'\t\tprobeUrl = probe.url;\n'
				'\t\tprobeSession = probe.session;\n'
				'\t\tupload(`${documentDirectory}${probe.file}`);\n'
				'\t});'
			),
		),
	]
	for old, new in replacements:
		assert source.count(old) == 1, f'App.svelte changed, cannot find {old!r}'
		source = source.replace(old, new)
	return source


def build(udid):
	run(
		'xcodebuild', '-workspace', 'Laborsnaps.xcworkspace', '-scheme', 'Laborsnaps',
		'-configuration', 'Release', '-destination', f'platform=iOS Simulator,id={udid}',
		'-derivedDataPath', 'build', 'build',
		cwd=APP / 'ios', env={**os.environ, 'LANG': 'en_US.UTF-8'},
	)  # fmt: skip
	return APP / 'ios/build/Build/Products/Release-iphonesimulator/Laborsnaps.app'


def install_probe_build(udid):
	screen = APP / 'App.svelte'
	original = screen.read_text()
	screen.write_text(probe_source(original))
	try:
		run('xcrun', 'simctl', 'install', udid, str(build(udid)))
	finally:
		screen.write_text(original)


def arrived(server_url, stem):
	with urllib.request.urlopen(f'{server_url}/api/state', timeout=10) as response:
		return stem in response.read().decode()


def upload_and_leave(udid, server_url, proxy_url, leave, session):
	stem = f'probe-{leave}-{session}'
	subprocess.run(['xcrun', 'simctl', 'terminate', udid, BUNDLE_ID], check=False, capture_output=True)
	container = Path(run('xcrun', 'simctl', 'get_app_container', udid, BUNDLE_ID, 'data').strip())
	pixels = np.random.default_rng().integers(0, 256, (3000, 3000, 3), dtype=np.uint8)
	Image.fromarray(pixels).save(container / 'Documents' / f'{stem}.png', compress_level=1)
	probe = {'url': proxy_url, 'session': session, 'file': f'{stem}.png'}
	(container / 'Documents' / 'probe.json').write_text(json.dumps(probe))
	run('xcrun', 'simctl', 'launch', udid, BUNDLE_ID)
	time.sleep(4)
	assert not arrived(server_url, stem), 'upload finished before leaving the app, so the run proves nothing'
	if leave == 'switch':
		run('xcrun', 'simctl', 'launch', udid, 'com.apple.Preferences')
	else:
		run('xcrun', 'simctl', 'terminate', udid, BUNDLE_ID)
	for _ in range(60):
		if arrived(server_url, stem):
			return True
		time.sleep(1)
	return False


def main():
	server_url = sys.argv[1]
	udid = booted_simulator()
	proxy_url = start_slow_proxy(urlsplit(server_url))
	failures = 0
	try:
		install_probe_build(udid)
		for leave, session, expected in RUNS:
			result = upload_and_leave(udid, server_url, proxy_url, leave, session)
			name = 'background' if session == BACKGROUND else 'foreground (control)'
			print(f'{name} session, {leave}: arrived={result}, expected={expected}', flush=True)
			failures += result != expected
	finally:
		run('xcrun', 'simctl', 'install', udid, str(build(udid)))
	sys.exit(1 if failures else 0)


if __name__ == '__main__':
	main()
