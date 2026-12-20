use std::{
    collections::VecDeque,
    mem::{size_of, zeroed},
    ptr,
    time::Duration,
};
use windows_sys::Win32::Media::Audio::*;
const SIZE: u32 = size_of::<WAVEHDR>() as _;
const ERROR: &str = "播放失败，请检查默认声音输出设备";
struct Block {
    head: Box<WAVEHDR>,
    _bytes: Vec<u8>,
}
pub struct Player {
    device: HWAVEOUT,
    blocks: VecDeque<Block>,
    odd: Option<u8>,
}
impl Player {
    pub fn new() -> Self {
        Self {
            device: ptr::null_mut(),
            blocks: VecDeque::new(),
            odd: None,
        }
    }
    fn release(&mut self) -> bool {
        if let Some(block) = self.blocks.front_mut() {
            // A successful unprepare is the driver's acknowledgement that it released this buffer.
            if unsafe { waveOutUnprepareHeader(self.device, block.head.as_mut(), SIZE) } != 0 {
                return false;
            }
            self.blocks.pop_front();
        }
        true
    }
    async fn drain(&mut self, n: usize) -> Result<(), String> {
        let start = std::time::Instant::now();
        while self.blocks.len() > n {
            if !self.release() {
                if start.elapsed().as_secs() > 8 {
                    return Err(ERROR.into());
                }
                tokio::time::sleep(Duration::from_millis(8)).await;
            }
        }
        Ok(())
    }
    pub async fn push(&mut self, mut data: Vec<u8>) -> Result<(), String> {
        if let Some(b) = self.odd.take() {
            data.insert(0, b)
        }
        if !data.len().is_multiple_of(2) {
            self.odd = data.pop()
        }
        for part in data.chunks(4800) {
            self.drain(19).await?;
            unsafe {
                if self.device.is_null() {
                    let fmt = WAVEFORMATEX {
                        wFormatTag: 1,
                        nChannels: 1,
                        nSamplesPerSec: 24000,
                        nAvgBytesPerSec: 48000,
                        nBlockAlign: 2,
                        wBitsPerSample: 16,
                        cbSize: 0,
                    };
                    if waveOutOpen(&mut self.device, u32::MAX, &fmt, 0, 0, 0) != 0 {
                        return Err(ERROR.into());
                    }
                }
                let mut bytes = part.to_vec();
                let mut head: Box<WAVEHDR> = Box::new(zeroed());
                head.lpData = bytes.as_mut_ptr();
                head.dwBufferLength = bytes.len() as _;
                if waveOutPrepareHeader(self.device, head.as_mut(), SIZE) != 0 {
                    return Err(ERROR.into());
                }
                let rc = waveOutWrite(self.device, head.as_mut(), SIZE);
                self.blocks.push_back(Block {
                    head,
                    _bytes: bytes,
                });
                if rc != 0 {
                    return Err(ERROR.into());
                }
            }
        }
        Ok(())
    }
    pub async fn finish(&mut self) -> Result<(), String> {
        if self.odd.is_some() {
            return Err("音频数据不完整".into());
        }
        self.drain(0).await
    }
}
impl Drop for Player {
    fn drop(&mut self) {
        if !self.device.is_null() {
            unsafe {
                waveOutReset(self.device);
                while !self.blocks.is_empty() {
                    if !self.release() {
                        // Never free memory that a malfunctioning device may still own.
                        std::mem::forget(self.blocks.pop_front().unwrap());
                    }
                }
                waveOutClose(self.device);
            }
        }
    }
}
