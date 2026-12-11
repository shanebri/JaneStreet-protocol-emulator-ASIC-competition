`timescale 1ns / 1ps
`default_nettype none

// Simulation model of the single clock buffer in the Arty shell.
module BUFG(input wire I, output wire O);
    assign O = I;
endmodule

module rmii_tx_tb;
    reg ref_clk = 0;
    always #10 ref_clk = !ref_clk;
    reg btn_reset = 1, btn_send = 0, word_mode = 1;
    wire [1:0] txd;
    wire tx_en, mdc;
    tri1 mdio;
    wire [3:0] led;
    arty_rmii_tx_top #(.DEBOUNCE_CYCLES(3), .BOOT_CYCLES(10), .POLL_CYCLES(100)) dut (.*);

    // A Clause 22 responder at address 3 exercises no-ack address discovery as
    // well as the exact advertisement, restart and negotiated-speed checks.
    reg phy_drive = 0, phy_bit = 0;
    assign mdio = phy_drive ? phy_bit : 1'bz;
    reg cable_link = 0, ten_full = 0;
    reg [15:0] advertisement = 0;
    reg restarted = 0, targeted_read = 0;
    reg [15:0] response;
    reg [63:0] received = 0;
    integer mdc_bits = 0;
    always @(posedge mdc) begin
        received = {received[62:0], mdio};
        mdc_bits = mdc_bits + 1;
        if (mdc_bits == 46) begin
            if (received[45:14] != 32'hffff_ffff || received[13:12] != 2'b01)
                $fatal(1, "Bad MDIO preamble/start");
            targeted_read = received[11:10] == 2'b10 && received[9:5] == 3;
            case (received[4:0])
                2: response = 16'h0007;
                3: response = 16'hc0f1;
                1: response = cable_link && restarted ? 16'h0024 : 16'h0000;
                31: response = ten_full ? 16'h1014 : 16'h1018;
                default: response = 16'hffff;
            endcase
        end
        if (mdc_bits == 64) begin
            if (received[29:28] == 2'b01) begin
                if (received[27:23] != 3 || received[17:16] != 2'b10)
                    $fatal(1, "Bad MDIO write address/turnaround");
                case (received[22:18])
                    4: begin
                        if (received[15:0] != 16'h0041) $fatal(1, "Bad advertisement");
                        advertisement = received[15:0];
                    end
                    0: begin
                        if (received[15:0] != 16'h1200 || advertisement != 16'h0041)
                            $fatal(1, "Bad auto-negotiation restart");
                        restarted = 1;
                    end
                    default: $fatal(1, "Unexpected PHY register write");
                endcase
            end
            mdc_bits = 0;
            targeted_read = 0;
        end
    end
    always @(negedge mdc) begin
        phy_drive = targeted_read && mdc_bits >= 47;
        if (phy_drive) phy_bit = mdc_bits == 47 ? 1'b0 : response[63-mdc_bits];
    end

    reg [7:0] observed [0:71];
    task automatic press;
        begin
            @(negedge ref_clk);
            btn_send = 1;
            repeat (10) @(negedge ref_clk);
            btn_send = 0;
        end
    endtask

    task automatic capture(input integer bytes);
        reg [1:0] symbol;
        begin
            @(posedge ref_clk);
            while (tx_en !== 1'b1) @(posedge ref_clk);
            for (integer byte_no = 0; byte_no < bytes; byte_no++) begin
                for (integer pair = 0; pair < 4; pair++) begin
                    symbol = txd;
                    observed[byte_no][pair*2 +: 2] = symbol;
                    for (integer tick = 0; tick < 10; tick++) begin
                        if (tx_en !== 1'b1 || txd !== symbol)
                            $fatal(1, "RMII discontinuity at byte %0d dibit %0d tick %0d", byte_no, pair, tick);
                        @(posedge ref_clk);
                    end
                end
            end
            if ({tx_en, txd} !== 3'b000) $fatal(1, "TX must return to idle at the frame boundary");
            wait (led[2] || led[3]);
            if (led[3]) $fatal(1, "FPGA fixture reported a PIO fault");
        end
    endtask

    task automatic check_frame;
        localparam [135:0] MARKER = "PIO RMII 10BASE-T";
        reg [31:0] crc;
        begin
            for (integer index = 0; index < 7; index++)
                if (observed[index] !== 8'h55) $fatal(1, "Bad preamble at %0d", index);
            if (observed[7] !== 8'hd5) $fatal(1, "Bad SFD");
            for (integer index = 8; index < 14; index++)
                if (observed[index] !== 8'hff) $fatal(1, "Bad destination address");
            if ({observed[14], observed[15], observed[16], observed[17], observed[18], observed[19]}
                !== 48'h020000000001) $fatal(1, "Bad source address");
            if ({observed[20], observed[21]} !== 16'h88b5) $fatal(1, "Bad EtherType");
            for (integer index = 0; index < 17; index++)
                if (observed[22+index] !== MARKER[(16-index)*8 +: 8]) $fatal(1, "Bad payload");
            for (integer index = 39; index < 68; index++)
                if (observed[index] !== 8'h00) $fatal(1, "Bad padding");
            crc = 32'hffff_ffff;
            for (integer index = 8; index < 68; index++) begin
                crc = crc ^ {24'd0, observed[index]};
                for (integer bit_no = 0; bit_no < 8; bit_no++)
                    crc = (crc >> 1) ^ (crc[0] ? 32'hedb8_8320 : 32'd0);
            end
            if ({observed[71], observed[70], observed[69], observed[68]} !== ~crc)
                $fatal(1, "Wrong on-wire Ethernet FCS, expected %08x", ~crc);
            $display("PASS frame: exact 2880-cycle TX_EN, 64-byte MAC frame, FCS %08x", ~crc);
        end
    endtask

    initial begin
        repeat (10) @(negedge ref_clk);
        btn_reset = 0;
        wait (dut.tx_idle);
        fork press(); capture(4); join
        for (integer index = 0; index < 4; index++)
            if (observed[index] !== 8'he4) $fatal(1, "Wrong walking-dibit test word");
        $display("PASS word: E4 E4 E4 E4, exact 160-cycle TX_EN");

        word_mode = 0;
        wait (restarted);
        cable_link = 1;
        wait (dut.link.management.done && dut.link.state == 5);
        repeat (8) @(posedge ref_clk);
        if (led[1] !== 1'b0) $fatal(1, "Wrong-speed link was accepted");
        press();
        repeat (50) begin
            @(posedge ref_clk);
            if (tx_en !== 1'b0) $fatal(1, "TX enabled before a 10BASE-T full duplex link");
        end
        ten_full = 1;
        wait (led[1]);
        if (!led[0]) $fatal(1, "No PHY discovered");
        $display("PASS PHY management: probe, advertise, restart, speed gate");
        repeat (2) begin
            fork press(); capture(72); join
            check_frame();
            repeat (20) @(posedge ref_clk);
        end
        cable_link = 0;
        wait (!led[1]);
        $display("PASS link loss clears frame-ready");
        $finish;
    end

    initial begin
        repeat (250_000) @(posedge ref_clk);
        $fatal(1, "Timeout waiting for a test phase");
    end
endmodule

`default_nettype wire
