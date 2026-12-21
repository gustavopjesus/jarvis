"""Tela do Jarvis: anéis holográficos + botão ligar/dormir. Versão 20261220a"""
import json, math, pathlib, tkinter as tk
BASE=pathlib.Path(__file__).resolve().parent
class Tela:
    def __init__(self):
        self.j=tk.Tk();self.j.title("Jarvis");self.j.geometry("900x700");self.j.configure(bg="black")
        self.c=tk.Canvas(self.j,bg="black",highlightthickness=0);self.c.pack(fill="both",expand=True)
        self.botao=tk.Button(self.j,text="LIGAR",font=("Segoe UI",16,"bold"),bg="#062a44",fg="#7fd4ff",activebackground="#0a4a73",command=self.alternar)
        self.botao.place(relx=.5,rely=.88,anchor="center",width=220,height=54)
        self.angulo=0;self.estado="desligado";self.desenhar();self.atualizar()
    def alternar(self):
        (BASE/"comando_tela.txt").write_text("dormir" if self.estado!="desligado" else "ligar",encoding="utf-8")
    def atualizar(self):
        try:self.estado=json.loads((BASE/"estado_jarvis.json").read_text(encoding="utf-8")).get("estado","desligado")
        except Exception:self.estado="desligado"
        self.botao.config(text="DORMIR" if self.estado!="desligado" else "LIGAR")
        self.j.after(500,self.atualizar)
    def desenhar(self):
        self.c.delete("all");w=self.c.winfo_width() or 900;h=self.c.winfo_height() or 700;cx,cy=w/2,h/2-30
        cor="#164e73" if self.estado=="desligado" else "#35b6ff"
        for r in (90,130,175,225):
            self.c.create_oval(cx-r,cy-r,cx+r,cy+r,outline=cor,width=2)
        for i in range(36):
            a=math.radians(self.angulo+i*10);r=205
            self.c.create_oval(cx+r*math.cos(a)-3,cy+r*math.sin(a)-3,cx+r*math.cos(a)+3,cy+r*math.sin(a)+3,fill=cor,outline="")
        saudacao="Boa noite, senhor" 
        self.c.create_text(cx,cy,text=saudacao,fill="white",font=("Segoe UI",26,"bold"))
        self.c.create_text(cx,cy+42,text=self.estado.upper(),fill="#7fd4ff",font=("Segoe UI",13))
        self.angulo=(self.angulo+2)%360;self.j.after(50,self.desenhar)
if __name__=="__main__":Tela().j.mainloop()
