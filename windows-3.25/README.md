# Larp Trinus para Windows · 3.25 W experimental

Para gerar o EXE com GitHub Actions, consulte [README-CI.md](README-CI.md).

Porta nativa de interface Tk e entrada Win32 para Windows x64. A versão Linux 3.25 permanece independente. O aplicativo usa o transporte Cardboard std2 experimental do Larp, com captura FFmpeg, JPEG, sensores e mouse relativo. A compatibilidade física com o Trinus Cardboard ainda precisa ser validada.

## Gerar no Windows

Requisitos

- Windows 10/11 x64, PowerShell 7 e Python x64 3.11 ou superior com Tcl/Tk.
- FFmpeg Windows x64 com gdigrab e encoder MJPEG. Prefira uma distribuição estática confiável. Guarde os avisos, licenças e materiais de redistribuição exigidos pela compilação escolhida.
- CMake e Visual Studio com ferramentas C++ x64 somente para o driver OpenVR opcional.

Na pasta do projeto, execute no PowerShell 7, ajustando os caminhos

```powershell
./build-windows.ps1 -FfmpegPath 'C:\ffmpeg\bin\ffmpeg.exe' -FfmpegNotices 'C:\ffmpeg\notices'
```

Acrescente `-OpenVR` para compilar também o driver experimental. O script cria um ambiente Python local, executa os testes e empacota com PyInstaller. O resultado é `dist\Larp-Trinus\Larp-Trinus.exe`. Distribua a pasta inteira, incluindo `_internal` e `notices`. Se o FFmpeg depender de DLLs externas, elas precisam estar disponíveis junto do executável FFmpeg empacotado. Use uma compilação estática ou inclua as DLLs apropriadas antes de distribuir.

A pasta de avisos fornecida deve conter as licenças e informações de código-fonte exigidas pela distribuição do FFmpeg usada. O script não baixa binários FFmpeg nem altera o firewall. A instalação de dependências Python usa a internet durante o build.

Para executar sem empacotar, instale FFmpeg no PATH e execute `python src/windows_app.py`.

## Uso

1. Conecte PC e celular à mesma rede local confiável e abra o Trinus Cardboard oficial.
2. Em Vídeo, selecione desktop, monitor ou janela. A transmissão envia a imagem inteira uma vez. O cliente projeta a imagem para os olhos.
3. Clique em Iniciar servidor. No celular, conecte ao PC pelo Trinus. Se necessário, permita o aplicativo no firewall apenas para redes privadas confiáveis.
4. Em Rastreamento, ative o mouse, mantenha o celular na posição neutra e clique em Recentralizar. Ajuste escala, suavização e inversão conforme o teste.
5. Para parar, desative o mouse ou pare o servidor. O Windows ou o jogo podem aplicar aceleração ou ignorar SendInput, especialmente com diferenças de integridade e entrada bruta.

A rede local não exige internet externa. O serviço legado não oferece criptografia ou autenticação forte nesta implementação. Use apenas LAN confiável. O cursor do sistema é excluído pelo gdigrab; cursores desenhados pelo próprio jogo podem permanecer na imagem.

## OpenVR experimental

O build opcional gera `dist\LarpTrinusOpenVR` com um driver HMD de monitor estendido. Ele recebe a pose relativa de `%LOCALAPPDATA%\LarpTrinus\hmd.txt` quando Exportar pose local está ativo em Rastreamento. A pose é orientacional, sem posição 6DoF. O arquivo usa timestamp UTC em nanossegundos e quaternion w,x,y,z.

O driver lê opcionalmente `%LOCALAPPDATA%\LarpTrinus\openvr.conf` com cinco valores separados por espaço, nesta ordem: x, y, largura, altura, IPD em metros. Sem o arquivo, usa 0 0 1920 1080 0.064. A área precisa corresponder a um monitor estendido real.

O registro é manual e altera a configuração do SteamVR. Se quiser testar, com SteamVR instalado, use `vrpathreg.exe adddriver "<caminho absoluto de dist\LarpTrinusOpenVR>"` e remova depois com `vrpathreg.exe removedriver "<mesmo caminho>"`. O utilitário costuma estar na pasta `bin\win64` do SteamVR. Não registre o driver se não puder configurar uma tela estendida adequada.

O driver usa projeção e distorção de identidade para teste. Não há calibração óptica validada, captura direta do compositor SteamVR ou driver de controles. A captura de uma janela visível depende do Windows e do compositor. Não há garantia de funcionamento com SteamVR real.

## Validação e limites

Os testes unitários cobrem comandos GDI, exclusão de cursor, geometria de monitores, estrutura Win32 simulada, bloqueio de entrada, orientação e suavização. O teste de loopback usa FFmpeg real com imagem sintética, cliente Cardboard simulado e sensores sintéticos. O código C++ pode ser verificado por compilação local, mas exige build e teste no Windows para validar a DLL.

Neste ambiente Linux, o executável Windows e o driver Windows ainda não foram gerados. PyInstaller precisa do sistema de destino para empacotar. A interface, SendInput, gdigrab, firewall, SteamVR e o celular físico precisam de validação no Windows.

Logs de FFmpeg ficam em `%LOCALAPPDATA%\LarpTrinus\ffmpeg.log`. Ajustes ficam em `%LOCALAPPDATA%\larp-trinus`. O aplicativo não muda configurações globais de rede ou entrada.

## Licenças

Consulte `TRANSPORT-LICENSE.txt` e `openvr/OPENVR-LICENSE.txt`. O SDK OpenVR pertence à Valve. FFmpeg e PyInstaller têm licenças próprias. Verifique as obrigações da distribuição específica antes de redistribuir.
