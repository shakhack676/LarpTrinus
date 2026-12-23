# Validação da porta Windows

Ambiente disponível nesta etapa: Linux x86_64. Nenhuma execução em Windows ou em celular físico foi realizada.

- 9 testes passaram e 2 foram ignorados por exigir Win32 real. O loopback usou FFmpeg real com imagem sintética, negociação Cardboard simulada e pacotes de orientação sintéticos.
- A interface Tk passou por teste oculto de navegação, iniciar/parar e ativação simulada do mouse.
- O backend SendInput foi testado com função simulada e layout de estruturas de 64 bits. Nenhum cursor real foi movido.
- O código do driver OpenVR compilou como biblioteca de teste em Linux. A DLL Windows e o SteamVR permanecem sem validação.
- Um empacotamento PyInstaller de teste em Linux executou o autoteste. Esse artefato Linux não é distribuído como executável Windows.

O build Windows executa também os testes nativos de enumeração de monitores e inicialização do backend SendInput sem eventos. A captura GDI real, a interface no Windows, o firewall, o aplicativo oficial no celular e o driver SteamVR precisam de teste no ambiente de destino.

O modo padrão envia uma única imagem monoscópica. A projeção óptica é responsabilidade do cliente. O suporte a jogos que ignoram SendInput, à captura de conteúdo protegido e ao compositor SteamVR não é garantido.
