class Processador:
    def __init__(self):
        print("Processador iniciado!")

    def processar(self, dados):
        print("Dados recebidos para processamento: ")
        print(dados)

        resultado = {
            "mensagem": "Dados processados com sucesso!",
            "quantidade_campos": len(dados)
        }

        return resultado
