<script lang="ts">
	import {
		FileSystemSessionType,
		FileSystemUploadType,
		uploadAsync,
	} from '@symbiote-native/file-system/legacy';
	import {
		launchCameraAsync,
		launchImageLibraryAsync,
		requestCameraPermissionsAsync,
	} from '@symbiote-native/image-picker';
	import { SERVER_URL } from './config';

	let status = $state('Ready');

	async function upload(uri: string) {
		status = 'Uploading';
		const response = await uploadAsync(`${SERVER_URL}/api/snaps`, uri, {
			sessionType: FileSystemSessionType.BACKGROUND,
			uploadType: FileSystemUploadType.MULTIPART,
			fieldName: 'files',
		});
		const accepted =
			response.status === 200 && JSON.parse(response.body).accepted === 1;
		status = accepted
			? 'Sent'
			: `Server refused the photo (${response.status})`;
	}

	async function send(pick: typeof launchCameraAsync) {
		try {
			const result = await pick({ quality: 0.8 });
			if (!result.canceled) await upload(result.assets[0].uri);
		} catch (error) {
			status = `Failed: ${error instanceof Error ? error.message : error}`;
		}
	}

	async function takePhoto() {
		const permission = await requestCameraPermissionsAsync();
		if (permission.granted) await send(launchCameraAsync);
		else status = 'Camera access is off';
	}
</script>

<safe-area-view class="screen">
	<pressable class="button" onPress={takePhoto}>
		<text class="label">Take photo</text>
	</pressable>
	<pressable class="button" onPress={() => send(launchImageLibraryAsync)}>
		<text class="label">Choose photo</text>
	</pressable>
	<text class="status">{status}</text>
</safe-area-view>

<style>
	.screen {
		flex: 1;
		background-color: #ffffff;
		justify-content: center;
		gap: 16px;
		padding: 32px;
	}

	.button {
		align-items: center;
		border-radius: 12px;
		padding: 18px;
		background-color: #111111;
	}

	.label {
		color: #ffffff;
		font-size: 17px;
		font-weight: bold;
	}

	.status {
		color: #111111;
		font-size: 15px;
		text-align: center;
	}
</style>
